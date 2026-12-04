// zod'ni shu modul orqali import qiling: CSP'da 'unsafe-eval' yo'q (next.config.ts), zod esa JIT tezlatkichi uchun
// `new Function("")` bilan tekshiradi — bu har sxema yaratilganda CSP buzilishi sifatida qayd etiladi.
// jitless rejimida tekshiruv umuman bajarilmaydi (validatsiya natijasi o'zgarmaydi).
import { z } from 'zod';

z.config({ jitless: true });

export { z };
