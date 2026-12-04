# AKM MONITORING

O'zbekiston Milliy kutubxonasi uchun hududiy axborot-kutubxona markazlari (AKM) hisobotlarini yig'ish, tekshirish va
baholash tizimi.

| Papka | Nima |
|---|---|
| [backend/](backend/README.md) | Django + DRF + PostgreSQL — haqiqat manbai (API, tekshiruv dvigateli, admin) |
| [frontend/](frontend/README.md) | Next.js 16 — foydalanuvchi interfeysi (`NEXT_PUBLIC_AKM_DRF=1` — backend bilan) |
| [deploy/](deploy/DEPLOY.md) | **Serverga o'rnatish — Linux**: Docker compose, Caddy (HTTPS), zaxira / tiklash / yangilash skriptlari |
| [deploy/windows/](deploy/windows/WINDOWS.md) | **Serverga o'rnatish — Windows Server 2019** (Docker'siz): PostgreSQL + Python + Node + Caddy, Windows xizmatlari (NSSM), PowerShell skriptlari |

- Loyiha haqida: [frontend/docs/LOYIHA-HAQIDA.md](frontend/docs/LOYIHA-HAQIDA.md); backend rejasi:
  [frontend/docs/DRF-BACKEND-REJA.md](frontend/docs/DRF-BACKEND-REJA.md).
- Lokal ishlab chiqish: [backend/README.md](backend/README.md) («Ishga tushirish») va `.claude/launch.json` (preview).
- Production: Linux — [deploy/DEPLOY.md](deploy/DEPLOY.md) (`./scripts/init.sh`); Windows Server —
  [deploy/windows/WINDOWS.md](deploy/windows/WINDOWS.md) (`install.ps1`). Arxiv ikkalasi uchun bitta: `deploy/scripts/package.ps1`.
