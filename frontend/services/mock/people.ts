// Mock shaxslar — barcha ismlar to'qima.
import { pick } from './rng';

const MALE = ['Aziz', 'Bobur', 'Jasur', 'Rustam', 'Sardor', 'Otabek', 'Sherzod', 'Ulugbek', 'Farrux', 'Doniyor', 'Akmal', 'Bahodir', 'Nodir', 'Temur', 'Anvar'];
const FEMALE = ['Dilnoza', 'Nilufar', 'Gulnora', 'Malika', 'Zulfiya', 'Shahnoza', 'Feruza', 'Madina', 'Mohira', 'Nodira', 'Sevara', 'Gulbahor', 'Umida', 'Dildora', 'Barno'];
const SURNAMES = ['Karimov', 'Rahimov', 'Yusupov', 'Tursunov', 'Aliyev', 'Ergashev', 'Sobirov', 'Qodirov', 'Nazarov', 'Xolmatov', 'Ismoilov', 'Mirzayev', 'Jo\'rayev', 'Abdullayev', 'Saidov', 'Umarov', 'Hamidov', 'Latipov'];
const PATRONYMIC_M = ['Akmalovich', 'Rustamovich', 'Baxtiyorovich', 'Olimovich', 'Shavkatovich', 'Anvarovich', 'Tohirovich'];
const PATRONYMIC_F = ['Akmalovna', 'Rustamovna', 'Baxtiyorovna', 'Olimovna', 'Shavkatovna', 'Anvarovna', 'Tohirovna'];
const STREETS = ['Mustaqillik', 'Navoiy', 'Amir Temur', 'Bobur', 'Istiqlol', "Do'stlik", 'Ibn Sino', 'Ulug\'bek', 'Mirzo Ulug\'bek', 'Alisher Navoiy', 'Beruniy', 'Yoshlik'];

export function personName(rng: () => number): { fullName: string; female: boolean } {
  const female = rng() < 0.65; // kutubxona sohasida ayollar ko'pchilik
  const first = pick(rng, female ? FEMALE : MALE);
  const sur = pick(rng, SURNAMES);
  const pat = pick(rng, female ? PATRONYMIC_F : PATRONYMIC_M);
  return { fullName: `${female ? sur + 'a' : sur} ${first} ${pat}`, female };
}

export function streetAddress(rng: () => number): string {
  return `${pick(rng, STREETS)} ko'chasi, ${Math.floor(rng() * 120) + 1}-uy`;
}

export function phone(rng: () => number, code: string): string {
  const d = () => Math.floor(rng() * 10);
  return `+998 (${code}) ${2}${d()}${d()}-${d()}${d()}-${d()}${d()}`;
}

export const PHONE_CODES: Record<string, string> = {
  qr: '61',
  an: '74',
  bu: '65',
  ji: '72',
  qa: '75',
  nv: '79',
  nm: '69',
  sa: '66',
  su: '76',
  si: '67',
  tv: '70',
  fa: '73',
  xo: '62',
  ts: '71',
};

export function slugify(s: string): string {
  return s
    .toLowerCase()
    .replace(/[''ʻʼ`]/g, '')
    .replace(/[^a-z0-9]+/g, '')
    .slice(0, 18);
}
