// 14 hudud va 189 tuman/shahar. Namangan — seed'dagi 12 ta nom.
// Koordinatalar — hudud markazining taxminiy nuqtasi (profil xaritasi uchun).

export interface RegionSeed {
  id: string;
  name: string;
  shortName: string;
  akmName: string;
  population: number;
  center: { lat: number; lng: number };
  tile: { x: number; y: number };
  districts: string[];
}

export const REGIONS: RegionSeed[] = [
  {
    id: 'qr',
    name: "Qoraqalpog'iston Respublikasi",
    shortName: "Qoraqalpog'iston",
    akmName: "Qoraqalpog'iston Respublikasi axborot-kutubxona markazi",
    population: 2_000_000,
    center: { lat: 42.46, lng: 59.6 },
    tile: { x: 0, y: 0 },
    districts: [
      'Amudaryo', 'Beruniy', "Bo'zatov", 'Chimboy', "Ellikqal'a", 'Kegeyli', "Mo'ynoq", 'Nukus tumani', "Qanliko'l",
      "Qo'ng'irot", "Qorao'zak", 'Shumanay', 'Taxiatosh', "Taxtako'pir", "To'rtko'l", "Xo'jayli", 'Nukus shahri',
    ],
  },
  {
    id: 'an',
    name: 'Andijon viloyati',
    shortName: 'Andijon',
    akmName: 'Andijon viloyati axborot-kutubxona markazi',
    population: 3_340_000,
    center: { lat: 40.78, lng: 72.34 },
    tile: { x: 7, y: 1 },
    districts: [
      'Andijon tumani', 'Asaka', 'Baliqchi', "Bo'ston", 'Buloqboshi', 'Izboskan', 'Jalaquduq', "Xo'jaobod",
      "Qo'rg'ontepa", 'Marhamat', "Oltinko'l", 'Paxtaobod', 'Shahrixon', "Ulug'nor", 'Andijon shahri',
    ],
  },
  {
    id: 'bu',
    name: 'Buxoro viloyati',
    shortName: 'Buxoro',
    akmName: 'Buxoro viloyati axborot-kutubxona markazi',
    population: 2_030_000,
    center: { lat: 39.77, lng: 64.42 },
    tile: { x: 2, y: 1 },
    districts: ['Olot', 'Buxoro tumani', "G'ijduvon", 'Jondor', 'Kogon tumani', "Qorako'l", 'Qorovulbozor', 'Peshku', 'Romitan', 'Shofirkon', 'Vobkent', 'Buxoro shahri'],
  },
  {
    id: 'ji',
    name: 'Jizzax viloyati',
    shortName: 'Jizzax',
    akmName: 'Jizzax viloyati axborot-kutubxona markazi',
    population: 1_470_000,
    center: { lat: 40.12, lng: 67.84 },
    tile: { x: 4, y: 1 },
    districts: ['Arnasoy', 'Baxmal', "Do'stlik", 'Forish', "G'allaorol", 'Sharof Rashidov', "Mirzacho'l", 'Paxtakor', 'Yangiobod', 'Zomin', 'Zafarobod', 'Zarbdor', 'Jizzax shahri'],
  },
  {
    id: 'qa',
    name: 'Qashqadaryo viloyati',
    shortName: 'Qashqadaryo',
    akmName: 'Qashqadaryo viloyati axborot-kutubxona markazi',
    population: 3_500_000,
    center: { lat: 38.86, lng: 65.79 },
    tile: { x: 3, y: 2 },
    districts: [
      'Chiroqchi', "Dehqonobod", "G'uzor", 'Qamashi', 'Qarshi tumani', 'Koson', 'Kasbi', 'Kitob', 'Mirishkor', 'Muborak', 'Nishon',
      'Shahrisabz tumani', "Yakkabog'", "Ko'kdala", 'Qarshi shahri',
    ],
  },
  {
    id: 'nv',
    name: 'Navoiy viloyati',
    shortName: 'Navoiy',
    akmName: 'Navoiy viloyati axborot-kutubxona markazi',
    population: 1_050_000,
    center: { lat: 40.1, lng: 65.38 },
    tile: { x: 2, y: 0 },
    districts: ['Konimex', 'Karmana', 'Qiziltepa', 'Xatirchi', 'Navbahor', 'Nurota', 'Tomdi', 'Uchquduq', 'Navoiy shahri'],
  },
  {
    id: 'nm',
    name: 'Namangan viloyati',
    shortName: 'Namangan',
    akmName: 'Nodirabegim nomidagi Namangan viloyati AKM',
    population: 3_000_000,
    center: { lat: 41.0, lng: 71.67 },
    tile: { x: 6, y: 1 },
    districts: ['Kosonsoy', 'Mingbuloq', 'Namangan tumani', 'Norin', 'Pop', "To'raqo'rg'on", 'Uychi', "Uchqo'rg'on", 'Chortoq', 'Chust', "Yangiqo'rg'on", 'Davlatobod'],
  },
  {
    id: 'sa',
    name: 'Samarqand viloyati',
    shortName: 'Samarqand',
    akmName: 'Samarqand viloyati axborot-kutubxona markazi',
    population: 4_200_000,
    center: { lat: 39.65, lng: 66.96 },
    tile: { x: 3, y: 1 },
    districts: [
      "Bulung'ur", 'Ishtixon', 'Jomboy', "Kattaqo'rg'on tumani", "Qo'shrabot", 'Narpay', 'Nurobod', 'Oqdaryo', 'Paxtachi', 'Payariq',
      "Pastdarg'om", 'Samarqand tumani', 'Toyloq', 'Urgut', 'Samarqand shahri',
    ],
  },
  {
    id: 'su',
    name: 'Surxondaryo viloyati',
    shortName: 'Surxondaryo',
    akmName: 'Surxondaryo viloyati axborot-kutubxona markazi',
    population: 2_800_000,
    center: { lat: 37.94, lng: 67.57 },
    tile: { x: 4, y: 2 },
    districts: [
      'Angor', 'Bandixon', 'Boysun', 'Denov', "Jarqo'rg'on", 'Qiziriq', "Qumqo'rg'on", 'Muzrabot', 'Oltinsoy', 'Sariosiyo', 'Sherobod',
      "Sho'rchi", 'Termiz tumani', 'Uzun', 'Termiz shahri',
    ],
  },
  {
    id: 'si',
    name: 'Sirdaryo viloyati',
    shortName: 'Sirdaryo',
    akmName: 'Sirdaryo viloyati axborot-kutubxona markazi',
    population: 910_000,
    center: { lat: 40.49, lng: 68.78 },
    tile: { x: 5, y: 1 },
    districts: ['Oqoltin', 'Boyovut', 'Guliston tumani', 'Xovos', 'Mirzaobod', 'Sayxunobod', 'Sardoba', 'Sirdaryo tumani', 'Guliston shahri'],
  },
  {
    id: 'tv',
    name: 'Toshkent viloyati',
    shortName: 'Toshkent vil.',
    akmName: 'Toshkent viloyati axborot-kutubxona markazi',
    population: 3_000_000,
    center: { lat: 41.0, lng: 69.6 },
    tile: { x: 6, y: 0 },
    districts: [
      'Bekobod tumani', "Bo'stonliq", "Bo'ka", 'Chinoz', 'Qibray', 'Ohangaron tumani', "Oqqo'rg'on", 'Parkent', 'Piskent', 'Quyi Chirchiq',
      "O'rta Chirchiq", "Yangiyo'l tumani", 'Yuqori Chirchiq', 'Zangiota', 'Toshkent tumani', 'Angren shahri', 'Chirchiq shahri',
    ],
  },
  {
    id: 'fa',
    name: "Farg'ona viloyati",
    shortName: "Farg'ona",
    akmName: "Farg'ona viloyati axborot-kutubxona markazi",
    population: 4_000_000,
    center: { lat: 40.39, lng: 71.78 },
    tile: { x: 6, y: 2 },
    districts: [
      'Oltiariq', "Bag'dod", 'Beshariq', 'Buvayda', "Dang'ara", "Farg'ona tumani", 'Furqat', "Qo'shtepa", 'Quva', 'Rishton', "So'x",
      'Toshloq', "Uchko'prik", "O'zbekiston", 'Yozyovon', "Farg'ona shahri", "Qo'qon shahri",
    ],
  },
  {
    id: 'xo',
    name: 'Xorazm viloyati',
    shortName: 'Xorazm',
    akmName: 'Xorazm viloyati axborot-kutubxona markazi',
    population: 1_950_000,
    center: { lat: 41.55, lng: 60.63 },
    tile: { x: 1, y: 1 },
    districts: ["Bog'ot", 'Gurlan', 'Xonqa', 'Hazorasp', 'Xiva tumani', "Qo'shko'pir", 'Shovot', 'Urganch tumani', 'Yangiariq', 'Yangibozor', "Tuproqqal'a", 'Urganch shahri'],
  },
  {
    id: 'ts',
    name: 'Toshkent shahri',
    shortName: 'Toshkent sh.',
    akmName: 'Toshkent shahri axborot-kutubxona markazi',
    population: 3_100_000,
    center: { lat: 41.31, lng: 69.28 },
    tile: { x: 5, y: 0 },
    districts: ['Bektemir', 'Chilonzor', 'Mirobod', "Mirzo Ulug'bek", 'Olmazor', 'Sergeli', 'Shayxontohur', 'Uchtepa', 'Yakkasaroy', 'Yashnobod', 'Yunusobod'],
  },
];

export const TOTAL_DISTRICTS = REGIONS.reduce((s, r) => s + r.districts.length, 0);
