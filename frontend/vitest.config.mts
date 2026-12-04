import { defineConfig } from 'vitest/config';

export default defineConfig({
  resolve: { tsconfigPaths: true },
  test: {
    environment: 'node',
    // mock dunyo va analitika testlari og'ir — parallel ishlaganda 5 s yetmaydi
    testTimeout: 30_000,
    // backend testlari server rejimini talab qiladi (standart — mustaqil demo)
    env: { AKM_BACKEND: '1' },
    include: ['lib/**/*.test.ts', 'services/**/*.test.ts'],
  },
});
