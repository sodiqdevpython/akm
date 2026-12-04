from django.apps import AppConfig


class CoreConfig(AppConfig):
    name = "apps.core"
    label = "core"
    verbose_name = "Asos"

    def ready(self) -> None:
        from django.contrib.auth.signals import user_logged_in

        from . import schema  # noqa: F401 — OpenAPI kengaytmalari (sessiya cookie'si xavfsizlik sxemasi)

        # `last_login` ni kirish endpointi o'zi yangilaydi (queryset orqali — profil versiyasini oshirmasdan).
        # Django'ning standart qabul qiluvchisi `user.save()` chaqiradi va versiyani oshirib yuborardi.
        user_logged_in.disconnect(dispatch_uid="update_last_login")
