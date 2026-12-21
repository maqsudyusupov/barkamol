"""Buyruq satri orqali akkaunt boshqaruvi (Boshqaruvchi paneli tayyor bo'lguncha qulay yo'l).

Misollar:
  python -m app.manage create-student --username ali --password Parol123 \
      --first-name Ali --last-name Valiyev --birth-date 2005-03-21 --course-start-date 2026-11-01
  python -m app.manage create-teacher --username ustoz1 --password Parol123 \
      --first-name Bobur --last-name Karimov --birth-date 1990-05-10
  python -m app.manage create-founder --username founder --password KuchliParol-2026   # (kamida 12 belgi)
  python -m app.manage create-developer --username dev --password KuchliParol-2026
  python -m app.manage list-users [--role student]
  python -m app.manage reset-password --username ali --password YangiParol123
  python -m app.manage force-logout --username ali
  python -m app.manage check                 # ishga tushirishdan oldingi tekshiruv
  python -m app.manage media-gc [--apply]    # ishlatilmagan fayllarni tozalash
  python -m app.manage export-content paket.zip            # kontent paketi: savollar, testlar, darslar, materiallar + media (akkauntlarsiz)
  python -m app.manage import-content paket.zip [--force]  # paketni YANGI o'rnatishga yuklash (xizmat to'xtatilgan bo'lsin)
"""
import argparse
import getpass
import sys

from .config import get_settings
from .db import connect, init_db
from .errors import ServiceError
from .services import auth, content_pack, founder, maintenance


def _founder_id(conn) -> int:
    """Amalni bajaruvchi (audit uchun): avval Dasturchi, bo'lmasa Boshqaruvchi."""
    row = conn.execute("SELECT id FROM users WHERE role IN ('developer','founder') ORDER BY role='developer' DESC, id LIMIT 1").fetchone()
    if not row:
        sys.exit("Dasturchi akkaunti yo'q. Avval: python -m app.seed")
    return row[0]


def _user_id(conn, username: str) -> int:
    row = conn.execute("SELECT id FROM users WHERE username=?", (username,)).fetchone()
    if not row:
        sys.exit(f"'{username}' topilmadi.")
    return row[0]


def _password(args) -> str:
    return args.password or getpass.getpass("Parol: ")


def run(argv=None) -> None:
    p = argparse.ArgumentParser(prog="app.manage")
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("create-student", "create-teacher"):
        s = sub.add_parser(name)
        s.add_argument("--username", required=True)
        s.add_argument("--password")
        s.add_argument("--first-name", required=True)
        s.add_argument("--last-name", required=True)
        s.add_argument("--birth-date", required=True, help="YYYY-MM-DD")
        s.add_argument("--phone")
        if name == "create-student":
            s.add_argument("--course-start-date", required=True, help="YYYY-MM-DD")
    s = sub.add_parser("list-users"); s.add_argument("--role", choices=["student", "teacher", "founder", "developer"])
    s = sub.add_parser("reset-password"); s.add_argument("--username", required=True); s.add_argument("--password")
    s = sub.add_parser("force-logout"); s.add_argument("--username", required=True)
    s = sub.add_parser("create-founder"); s.add_argument("--username", required=True); s.add_argument("--password")
    s = sub.add_parser("create-developer"); s.add_argument("--username", required=True); s.add_argument("--password")
    sub.add_parser("check")
    s = sub.add_parser("media-gc"); s.add_argument("--apply", action="store_true")
    s = sub.add_parser("export-content"); s.add_argument("file")
    s = sub.add_parser("import-content"); s.add_argument("file"); s.add_argument("--force", action="store_true")
    args = p.parse_args(argv)

    cfg = get_settings()
    if args.cmd in ("export-content", "import-content"):   # akkaunt/actor kerak emas
        try:
            if args.cmd == "export-content":
                r = content_pack.export_pack(cfg, args.file)
                print(f"Tayyor: {r['path']}  {r['counts']}  media fayllar: {r['media_files']}" + (f" (topilmadi: {r['media_missing']})" if r["media_missing"] else ""))
            else:
                r = content_pack.import_pack(cfg, args.file, args.force)
                print(f"Kontent yuklandi: {r['manifest']['counts']}  media nusxalandi: {r['media_copied']}")
        except ServiceError as e:
            sys.exit(f"Xato: {e.message}")
        return
    conn = connect(cfg.db_path)
    init_db(conn)
    actor = _founder_id(conn)
    try:
        if args.cmd in ("create-student", "create-teacher"):
            role = "student" if args.cmd == "create-student" else "teacher"
            u = founder.create_user(
                conn, cfg, actor, username=args.username, password=_password(args), role=role,
                first_name=args.first_name, last_name=args.last_name, phone=args.phone,
                birth_date=args.birth_date, course_start_date=getattr(args, "course_start_date", None))
            print(f"Yaratildi: {u['username']} ({role}). Birinchi kirishda parolni almashtirish so'raladi.")
        elif args.cmd in ("create-founder", "create-developer"):
            role = args.cmd.split("-")[1]
            u = founder.create_user(conn, cfg, actor, username=args.username, password=_password(args), role=role, actor_role="developer")
            print(f"Yaratildi: {u['username']} ({role}).")
        elif args.cmd == "list-users":
            for u in founder.list_users(conn, args.role, limit=50):
                print(f"{u['id']:>3}  {u['username']:<16} {u['role']:<8} {u['status']:<8} "
                      f"{u['first_name'] or ''} {u['last_name'] or ''}  {u['birth_date'] or ''}  {u['course_start_date'] or ''}")
        elif args.cmd == "reset-password":
            auth.reset_password(conn, cfg, actor, _user_id(conn, args.username), _password(args))
            print("Parol almashtirildi, eski sessiyalar bekor qilindi.")
        elif args.cmd == "check":
            rows = maintenance.preflight(conn, cfg)
            for lvl, name, note in rows:
                print(f"[{lvl:<13}] {name}" + (f" — {note}" if note else ""))
            if any(r[0] == "XATO" for r in rows):
                sys.exit(1)
        elif args.cmd == "media-gc":
            r = maintenance.media_gc(conn, cfg.media_dir, apply=args.apply)
            print(f"Ishlatilmagan fayllar: {r['orphans']} ({r['freed_bytes'] // 1024} KB)" + (" — o'chirildi." if r["applied"] else " — o'chirish uchun --apply."))
        elif args.cmd == "force-logout":
            n = auth.force_logout(conn, actor, _user_id(conn, args.username))
            print(f"Bekor qilingan sessiyalar: {n}")
    except ServiceError as e:
        sys.exit(f"Xato: {e.message}")


if __name__ == "__main__":
    run()
