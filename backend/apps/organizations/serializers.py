"""`organizations` so'rov va javob sxemalari. JSON maydon nomlari — camelCase (`frontend/types/domain.ts` bilan bir xil).

Javob sxemalari (`…Serializer`) — OpenAPI shartnomasi; javobning o'zi `payloads.py` da yig'iladi (moslik
`tests/test_openapi.py` da tekshiriladi). So'rov sxemalari (`…PatchSerializer`, `…InputSerializer`) — o'sha maydonlar,
lekin hammasi ixtiyoriy va noma'lum kalitlar rad etiladi.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from django.utils import timezone
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.core.serializers import UzSerializer

from .building import LINKED_FORMS
from .models import MobilePointKind, OrgLevel, OrgStatus, OrgType, PhotoKind, RequestStatus
from .profile import SOCIAL_KEYS

DAYS = ("Du", "Se", "Ch", "Pa", "Ju", "Sh", "Ya")
MAX_PHONES = 10
MAX_PHOTOS = 10
MAX_MOBILE_POINTS = 50
MAX_DIRECTOR_HISTORY = 50

PHONE_PATTERN = r"^\+998[\s()\d-]{9,}$"
HTTP_URL_PATTERN = r"^https?://[^\s/$.?#][^\s]*$"
#: fayl havolasi: to'liq http(s) manzil yoki sayt ichidagi yo'l (`/media/…`)
FILE_URL_PATTERN = r"^(https?://[^\s/$.?#][^\s]*|/(?!/)[^\s]*)$"
TIME_PATTERN = r"^([01]\d|2[0-3]):[0-5]\d$"

UNKNOWN_FIELD = "Noma'lum maydon"


def phone_field(**kwargs: Any) -> serializers.RegexField:
    return serializers.RegexField(
        PHONE_PATTERN,
        max_length=32,
        error_messages={"invalid": "Telefon +998 bilan boshlanishi kerak (masalan +998 (69) 555-01-01)"},
        **kwargs,
    )


def url_field(**kwargs: Any) -> serializers.RegexField:
    return serializers.RegexField(
        HTTP_URL_PATTERN, max_length=300, error_messages={"invalid": "To'liq havola kiriting (https://…)"}, **kwargs
    )


def file_url_field(**kwargs: Any) -> serializers.RegexField:
    return serializers.RegexField(
        FILE_URL_PATTERN, max_length=500, error_messages={"invalid": "Havola https://… yoki /… ko'rinishida bo'lishi kerak"}, **kwargs
    )


def email_field(**kwargs: Any) -> serializers.EmailField:
    return serializers.EmailField(max_length=254, error_messages={"invalid": "E-pochta manzili noto'g'ri"}, **kwargs)


def time_field(**kwargs: Any) -> serializers.RegexField:
    return serializers.RegexField(
        TIME_PATTERN, error_messages={"invalid": "Vaqt SS:DD ko'rinishida bo'lishi kerak (masalan 09:00)"}, **kwargs
    )


OPTIONAL_TEXT: dict[str, Any] = {"allow_null": True, "allow_blank": True}


class PatchMixin:
    """Qisman so'rov: barcha maydonlar ixtiyoriy; sxemada yo'q kalit jim o'tkazib yuborilmaydi (400)."""

    #: alohida tushuntirish kerak bo'lgan kalitlar: kalit → xabar
    unknown_messages: Mapping[str, str] = {}
    #: `required` bo'lib qoladigan maydonlar
    always_required: tuple[str, ...] = ()

    def get_fields(self) -> dict[str, serializers.Field]:
        fields = super().get_fields()  # type: ignore[misc]
        for name, field in fields.items():
            if name not in self.always_required:
                field.required = False
        return fields

    def to_internal_value(self, data: Any) -> Any:
        if isinstance(data, Mapping):
            unknown = [key for key in data if key not in self.fields]  # type: ignore[attr-defined]
            if unknown:
                raise serializers.ValidationError({str(key): [self.unknown_messages.get(str(key), UNKNOWN_FIELD)] for key in unknown})
        return super().to_internal_value(data)  # type: ignore[misc]


# ───────────── profil qismlari ─────────────


class DirectorSerializer(UzSerializer):
    fullName = serializers.CharField(max_length=200, allow_blank=True)
    position = serializers.CharField(max_length=200, allow_blank=True)
    photoUrl = file_url_field(**OPTIONAL_TEXT)
    phone = phone_field(**OPTIONAL_TEXT)
    email = email_field(**OPTIONAL_TEXT)
    appointedAt = serializers.DateField(allow_null=True, help_text="Tayinlangan sana (YYYY-MM-DD)")


class DirectorHistorySerializer(UzSerializer):
    fullName = serializers.CharField(max_length=200)
    to = serializers.DateField(allow_null=True, help_text="null — hozir ham ishlayapti")

    def get_fields(self) -> dict[str, serializers.Field]:
        fields = super().get_fields()
        # «from» — Python kalit so'zi, shuning uchun sinf atributi sifatida e'lon qilib bo'lmaydi
        return {"fullName": fields["fullName"], "from": serializers.DateField(), "to": fields["to"]}

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        if attrs.get("to") and attrs["to"] < attrs["from"]:
            raise serializers.ValidationError({"to": ["Tugash sanasi boshlanish sanasidan oldin bo'lmasligi kerak"]})
        return attrs


class AddressSerializer(UzSerializer):
    region = serializers.CharField(max_length=200, allow_blank=True)
    district = serializers.CharField(max_length=200, allow_blank=True)
    street = serializers.CharField(max_length=300, allow_blank=True)
    landmark = serializers.CharField(max_length=300, **OPTIONAL_TEXT)


class LocationSerializer(UzSerializer):
    lat = serializers.FloatField(min_value=-90, max_value=90)
    lng = serializers.FloatField(min_value=-180, max_value=180)


class ContactsSerializer(UzSerializer):
    phones = serializers.ListField(child=phone_field())
    email = email_field(**OPTIONAL_TEXT)
    website = url_field(**OPTIONAL_TEXT)

    def validate_phones(self, value: list[str]) -> list[str]:
        if len(value) > MAX_PHONES:
            raise serializers.ValidationError(f"Telefonlar soni {MAX_PHONES} tadan oshmasligi kerak")
        return value


class WorkingHourSerializer(UzSerializer):
    day = serializers.ChoiceField(choices=DAYS, help_text="Hafta kuni: Du, Se, Ch, Pa, Ju, Sh, Ya")
    open = time_field(allow_null=True, help_text="Ochilish vaqti; null — dam olish kuni")
    close = time_field(allow_null=True)

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        opens, closes = attrs["open"], attrs["close"]
        if (opens is None) != (closes is None):
            raise serializers.ValidationError("Ochilish va yopilish vaqti birga ko'rsatiladi (dam olish kuni — ikkalasi ham null)")
        if opens is not None and opens >= closes:
            raise serializers.ValidationError("Yopilish vaqti ochilish vaqtidan keyin bo'lishi kerak")
        return attrs


class PhotoSerializer(UzSerializer):
    id = serializers.IntegerField()
    url = file_url_field()
    caption = serializers.CharField(max_length=200, allow_blank=True)
    kind = serializers.ChoiceField(choices=PhotoKind.choices)
    isMain = serializers.BooleanField()


class PhotoInputSerializer(PatchMixin, PhotoSerializer):
    """Ro'yxat elementi: `id` bor — mavjud surat yangilanadi, yo'q — yangi surat qo'shiladi."""

    always_required = ("url", "kind")
    id = serializers.IntegerField(min_value=1, allow_null=True)


class BuildingSerializer(UzSerializer):
    areaM2 = serializers.IntegerField(min_value=0, max_value=1_000_000, allow_null=True)
    readingRooms = serializers.IntegerField(min_value=0, max_value=1_000, allow_null=True)
    seats = serializers.IntegerField(min_value=0, max_value=100_000, allow_null=True)
    computers = serializers.IntegerField(min_value=0, max_value=100_000, allow_null=True)
    wifi = serializers.BooleanField(allow_null=True)


class SocialSerializer(UzSerializer):
    def get_fields(self) -> dict[str, serializers.Field]:
        return {key: url_field(**OPTIONAL_TEXT) for key in SOCIAL_KEYS}


class MobilePointSerializer(UzSerializer):
    id = serializers.IntegerField()
    name = serializers.CharField(max_length=200)
    address = serializers.CharField(max_length=300, allow_blank=True)
    kind = serializers.ChoiceField(choices=MobilePointKind.choices)


class MobilePointInputSerializer(PatchMixin, MobilePointSerializer):
    always_required = ("name", "kind")
    id = serializers.IntegerField(min_value=1, allow_null=True)


class ProfileSerializer(UzSerializer):
    fullName = serializers.CharField(max_length=300, allow_blank=True, help_text="To'liq rasmiy nomi")
    stir = serializers.RegexField(r"^\d{9}$", error_messages={"invalid": "STIR 9 ta raqamdan iborat bo'lishi kerak"}, **OPTIONAL_TEXT)
    foundedYear = serializers.IntegerField(min_value=1800, allow_null=True)
    director = DirectorSerializer()
    directorHistory = DirectorHistorySerializer(many=True)
    address = AddressSerializer()
    location = LocationSerializer(allow_null=True)
    contacts = ContactsSerializer()
    workingHours = WorkingHourSerializer(many=True)
    photos = PhotoSerializer(many=True)
    building = BuildingSerializer()
    social = SocialSerializer()
    mobilePoints = MobilePointSerializer(many=True)
    population = serializers.IntegerField(
        min_value=0, max_value=50_000_000, allow_null=True, help_text="Xizmat ko'rsatiladigan hudud aholisi (KPI: aholi qamrovi)"
    )


# ───────────── profil: so'rov ─────────────


class DirectorPatchSerializer(PatchMixin, DirectorSerializer):
    pass


class AddressPatchSerializer(PatchMixin, AddressSerializer):
    pass


class ContactsPatchSerializer(PatchMixin, ContactsSerializer):
    pass


class BuildingPatchSerializer(PatchMixin, BuildingSerializer):
    pass


class SocialPatchSerializer(PatchMixin, SocialSerializer):
    pass


def _unique(items: list[dict[str, Any]], key: str) -> bool:
    values = [item[key] for item in items if item.get(key) is not None]
    return len(values) == len(set(values))


class ProfilePatchSerializer(PatchMixin, ProfileSerializer):
    """Profilning o'zgartiriladigan qismi. Ro'yxatlar (`workingHours`, `photos`, `mobilePoints`, `directorHistory`,
    `contacts.phones`) to'liq almashtiriladi; `location` — butun obyekt yoki null."""

    director = DirectorPatchSerializer()
    address = AddressPatchSerializer()
    contacts = ContactsPatchSerializer()
    building = BuildingPatchSerializer()
    social = SocialPatchSerializer()
    photos = PhotoInputSerializer(many=True)
    mobilePoints = MobilePointInputSerializer(many=True)

    def validate_foundedYear(self, value: int | None) -> int | None:
        if value is not None and value > timezone.localdate().year:
            raise serializers.ValidationError("Tashkil etilgan yil kelajakda bo'lishi mumkin emas")
        return value

    def validate_directorHistory(self, value: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if len(value) > MAX_DIRECTOR_HISTORY:
            raise serializers.ValidationError(f"Yozuvlar soni {MAX_DIRECTOR_HISTORY} tadan oshmasligi kerak")
        return value

    def validate_workingHours(self, value: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if not _unique(value, "day"):
            raise serializers.ValidationError("Hafta kuni takrorlanmasligi kerak")
        return value

    def validate_photos(self, value: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if len(value) > MAX_PHOTOS:
            raise serializers.ValidationError(f"Suratlar soni {MAX_PHOTOS} tadan oshmasligi kerak")
        if sum(1 for item in value if item.get("isMain")) > 1:
            raise serializers.ValidationError("Faqat bitta surat asosiy bo'lishi mumkin")
        return self._known_ids(value, "photo_ids", "Bunday surat bu tashkilotda yo'q")

    def validate_mobilePoints(self, value: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if len(value) > MAX_MOBILE_POINTS:
            raise serializers.ValidationError(f"Punktlar soni {MAX_MOBILE_POINTS} tadan oshmasligi kerak")
        return self._known_ids(value, "mobile_point_ids", "Bunday punkt bu tashkilotda yo'q")

    def _known_ids(self, items: list[dict[str, Any]], context_key: str, message: str) -> list[dict[str, Any]]:
        if not _unique(items, "id"):
            raise serializers.ValidationError("Bitta element ro'yxatda ikki marta ko'rsatilgan")
        known = self.context.get(context_key)
        if known is not None and any(item.get("id") is not None and item["id"] not in known for item in items):
            raise serializers.ValidationError(message)
        return items


class OrganizationPatchSerializer(PatchMixin, UzSerializer):
    """`PATCH /api/organizations/<id>`: faqat yuborilgan maydonlar o'zgaradi.

    AKM — faqat `profile.*` (o'zgarish moderatsiyaga ketadi); boshqaruvchi — `name`, `shortName`, `type` ham
    (darhol saqlanadi). Holat, daraja va hudud bu yerda o'zgarmaydi — arxivlash va ko'chirish amallari bor."""

    always_required = ("version",)
    unknown_messages = {
        "status": "Holat alohida amal bilan o'zgaradi: arxivlash yoki faollashtirish",
        "regionId": "Hudud alohida amal bilan o'zgaradi: ko'chirish",
        "parentId": "Yuqori tashkilot ko'chirish amali bilan o'zgaradi",
        "level": "Tashkilot darajasi o'zgartirilmaydi",
    }

    version = serializers.IntegerField(min_value=1, help_text="Tashkilotning mijoz o'qigan versiyasi (optimistik qulf; mos kelmasa — 409)")
    name = serializers.CharField(max_length=300)
    shortName = serializers.CharField(max_length=100)
    type = serializers.ChoiceField(choices=OrgType.choices)
    profile = ProfilePatchSerializer()


# ───────────── tashkilot: javob ─────────────


class OrganizationSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    code = serializers.CharField(allow_null=True, help_text="Seed kaliti (mk, r-nm, d-nm-01 …); qo'lda yaratilganlarda null")
    level = serializers.ChoiceField(choices=OrgLevel.choices)
    parentId = serializers.IntegerField(allow_null=True, help_text="Yuqori tashkilot; Milliy kutubxonada null")
    name = serializers.CharField()
    shortName = serializers.CharField()
    type = serializers.ChoiceField(choices=OrgType.choices)
    regionId = serializers.IntegerField()
    status = serializers.ChoiceField(choices=OrgStatus.choices)
    version = serializers.IntegerField(help_text="Optimistik qulf: PATCH da shu qiymat qaytariladi")
    updatedAt = serializers.DateTimeField()
    restricted = serializers.BooleanField(
        help_text="true — tashkilot sizning qamrovingizdan tashqarida: faqat nomi, darajasi va hududi; profil tafsilotlari bo'sh"
    )
    profile = ProfileSerializer()


class HistoryEntrySerializer(serializers.Serializer):
    id = serializers.CharField()
    at = serializers.DateTimeField()
    by = serializers.CharField(help_text="O'zgartirgan foydalanuvchi F.I.Sh.")
    field = serializers.CharField(help_text="Maydon yo'li: shortName, profile.director.phone, status, regionId …")
    to = serializers.JSONField(allow_null=True)
    note = serializers.CharField(allow_null=True)

    def get_fields(self) -> dict[str, serializers.Field]:
        fields = super().get_fields()
        ordered = {name: fields[name] for name in ("id", "at", "by", "field")}
        ordered["from"] = serializers.JSONField(allow_null=True)
        ordered.update(to=fields["to"], note=fields["note"])
        return ordered


class OrganizationCardSerializer(OrganizationSerializer):
    history = HistoryEntrySerializer(many=True, help_text="O'zgarishlar tarixi, yangisi birinchi (qamrovdan tashqarida — bo'sh)")


class OrganizationListSerializer(serializers.Serializer):
    results = OrganizationSerializer(many=True)


class OrganizationQuerySerializer(UzSerializer):
    level = serializers.ChoiceField(choices=OrgLevel.choices, required=False)
    regionId = serializers.IntegerField(min_value=1, required=False)
    parentId = serializers.IntegerField(min_value=1, required=False)
    status = serializers.ChoiceField(choices=OrgStatus.choices, required=False)
    q = serializers.CharField(max_length=100, required=False, help_text="Nomi yoki qisqa nomi bo'yicha qidiruv")


class OrganizationCreateSerializer(PatchMixin, UzSerializer):
    """Yangi tashkilot (viloyat yoki tuman / shahar AKM). Yuqori tashkilot hudud bo'yicha o'zi aniqlanadi."""

    always_required = ("name", "shortName", "type", "level", "regionId")

    name = serializers.CharField(max_length=300)
    shortName = serializers.CharField(max_length=100)
    type = serializers.ChoiceField(choices=OrgType.choices)
    level = serializers.ChoiceField(choices=OrgLevel.choices)
    regionId = serializers.IntegerField(min_value=1)
    parentId = serializers.IntegerField(
        min_value=1, allow_null=True, help_text="Ixtiyoriy; berilsa, hududning viloyat AKMiga mos kelishi shart"
    )


class MoveSerializer(PatchMixin, UzSerializer):
    always_required = ("regionId",)
    regionId = serializers.IntegerField(min_value=1, help_text="Yangi hudud")


# ───────────── hududlar ─────────────


class TileSerializer(serializers.Serializer):
    x = serializers.IntegerField()
    y = serializers.IntegerField()


class RegionSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    code = serializers.CharField()
    name = serializers.CharField()
    shortName = serializers.CharField()
    population = serializers.IntegerField(allow_null=True)
    tile = TileSerializer(allow_null=True, help_text="Xarita katagi (ustun, qator)")


class RegionListSerializer(serializers.Serializer):
    results = RegionSerializer(many=True)


# ───────────── moderatsiya ─────────────


class PersonSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    fullName = serializers.CharField()


class ChangeSerializer(serializers.Serializer):
    field = serializers.CharField(help_text="Maydon yo'li, masalan profile.director.phone")
    to = serializers.JSONField(allow_null=True, help_text="So'ralgan yangi qiymat")

    def get_fields(self) -> dict[str, serializers.Field]:
        fields = super().get_fields()
        return {
            "field": fields["field"],
            "from": serializers.JSONField(allow_null=True, help_text="So'rov paytidagi qiymat"),
            "to": fields["to"],
        }


class ProfileRequestSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    orgId = serializers.IntegerField()
    status = serializers.ChoiceField(choices=RequestStatus.choices)
    changes = ChangeSerializer(many=True)
    requestedBy = PersonSerializer()
    requestedAt = serializers.DateTimeField()
    decidedBy = PersonSerializer(allow_null=True)
    decidedAt = serializers.DateTimeField(allow_null=True)
    note = serializers.CharField(allow_blank=True, help_text="Boshqaruvchi izohi")
    version = serializers.IntegerField()


class ProfileRequestListSerializer(serializers.Serializer):
    results = ProfileRequestSerializer(many=True)


class ProfileRequestQuerySerializer(UzSerializer):
    status = serializers.ChoiceField(choices=RequestStatus.choices, required=False)
    orgId = serializers.IntegerField(min_value=1, required=False)


class DecisionSerializer(PatchMixin, UzSerializer):
    always_required = ("decision",)
    decision = serializers.ChoiceField(
        choices=[RequestStatus.APPROVED, RequestStatus.REJECTED], help_text="approved — tasdiqlash, rejected — rad etish"
    )
    note = serializers.CharField(max_length=2000, allow_blank=True, help_text="Izoh (AKM ko'radi)")


class ProfileUpdateResultSerializer(serializers.Serializer):
    organization = OrganizationCardSerializer()
    request = ProfileRequestSerializer(
        allow_null=True, help_text="AKM o'zgarishi uchun yaratilgan (kutilayotgan) moderatsiya so'rovi; boshqaruvchi saqlaganda null"
    )


class DecisionResultSerializer(serializers.Serializer):
    request = ProfileRequestSerializer()
    organization = OrganizationCardSerializer()


# ───────────── «Bino va jihozlar» tahriri (docs/org-building-spec.md 4.2) ─────────────

MAX_SECTIONS = 50
MAX_ROWS = 500
MAX_VALUE = 5000
MAX_CELLS = 2000


@extend_schema_field(OpenApiTypes.OBJECT)
class FormValuesField(serializers.Field):
    """Shakl qiymatlari: `{qator kodi: {ustun yo'li: qiymat}}`. Qiymat — matn, son, mantiqiy, matnlar ro'yxati yoki `null`."""

    default_error_messages = {
        "invalid": "Qiymatlar {qator: {ustun: qiymat}} ko'rinishida bo'lishi kerak",
        "too_long": "Matn {max} belgidan oshmasligi kerak",
        "too_many": "Qiymatlar soni {max} tadan oshmasligi kerak",
    }

    def to_internal_value(self, data: Any) -> dict[str, dict[str, Any]]:
        if not isinstance(data, Mapping):
            self.fail("invalid")
        cells = 0
        for row, cols in data.items():
            if not isinstance(cols, Mapping) or len(str(row)) > 32:
                self.fail("invalid")
            for col, value in cols.items():
                cells += 1
                texts = value if isinstance(value, list) else [value] if isinstance(value, str) else []
                if len(str(col)) > 100 or not (value is None or isinstance(value, (str, int, float, bool, list))):
                    self.fail("invalid")
                if any(not isinstance(text, str) for text in texts):
                    self.fail("invalid")
                if sum(len(text) for text in texts) > MAX_VALUE:
                    self.fail("too_long", max=MAX_VALUE)
        if cells > MAX_CELLS:
            self.fail("too_many", max=MAX_CELLS)
        return {str(row): dict(cols) for row, cols in data.items()}

    def to_representation(self, value: Any) -> Any:
        return value


class BuildingFormPatchSerializer(PatchMixin, UzSerializer):
    always_required = ("code", "version", "values")
    code = serializers.ChoiceField(choices=LINKED_FORMS, help_text="Bog'langan shakl kodi")
    version = serializers.IntegerField(min_value=0, help_text="Mijoz o'qigan versiya; yozuv yo'q bo'lsa — 0")
    values = FormValuesField(help_text="Barcha qiymatlar: yuborilmagan katak olib tashlanadi")


class BuildingSectionSerializer(PatchMixin, UzSerializer):
    always_required = ("title", "rows")
    title = serializers.CharField(max_length=200, allow_blank=True)
    rows = serializers.ListField(
        child=serializers.ListField(child=serializers.CharField(max_length=MAX_VALUE, allow_blank=True), min_length=2, max_length=2),
        help_text="[[maydon nomi, qiymati], …] — ikkalasi ham matn",
    )

    def validate_rows(self, rows: list[list[str]]) -> list[list[str]]:
        for label, value in rows:
            if value and not label:
                raise serializers.ValidationError("Maydon nomini kiriting")
            if len(label) > 300:
                raise serializers.ValidationError("Maydon nomi 300 belgidan oshmasligi kerak")
        return rows


class BuildingQuestionnairePatchSerializer(PatchMixin, UzSerializer):
    always_required = ("id", "version", "sections")
    id = serializers.IntegerField(min_value=1, allow_null=True, help_text="null — «Qo'shimcha maydonlar» yozuvi yaratiladi")
    version = serializers.IntegerField(min_value=0, help_text="Mijoz o'qigan versiya; yozuv yo'q bo'lsa — 0")
    sections = BuildingSectionSerializer(many=True)

    def validate_sections(self, sections: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if len(sections) > MAX_SECTIONS:
            raise serializers.ValidationError(f"Bo'limlar soni {MAX_SECTIONS} tadan oshmasligi kerak")
        if sum(len(section["rows"]) for section in sections) > MAX_ROWS:
            raise serializers.ValidationError(f"Maydonlar soni {MAX_ROWS} tadan oshmasligi kerak")
        return sections


class BuildingDataPatchSerializer(PatchMixin, UzSerializer):
    form = BuildingFormPatchSerializer()
    questionnaire = BuildingQuestionnairePatchSerializer()
    confirmed = serializers.BooleanField(help_text="AKM uchun majburiy: ma'lumotlar to'g'riligini tasdiqlayman")

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        if "form" not in attrs and "questionnaire" not in attrs:
            raise serializers.ValidationError("O'zgarish yuborilmadi: `form` yoki `questionnaire` kerak")
        return attrs
