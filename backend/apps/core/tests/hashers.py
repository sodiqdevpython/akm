"""Testlar uchun tez argon2 (algoritm o'sha — argon2id, faqat xarajat parametrlari past)."""

from __future__ import annotations

from django.contrib.auth.hashers import Argon2PasswordHasher


class FastArgon2PasswordHasher(Argon2PasswordHasher):
    time_cost = 1
    memory_cost = 64
    parallelism = 1
