"""সার্ভারের টার্মিনাল থেকে অ্যাকাউন্ট-ব্যবস্থাপনা (ইমেইল-রিসেট নেই, তাই পাসওয়ার্ড ভুলে গেলে এটা দিয়ে রিসেট করুন)।
  python manage.py users
  python manage.py reset-password <ইউজারনেম>
  python manage.py delete-user <ইউজারনেম>
  python manage.py disable-2fa <ইউজারনেম>   (দুই-ধাপ যাচাইয়ের ডিভাইস হারালে)
Render-এ: সার্ভিসের Shell ট্যাব থেকে চালান (DATA_DIR একই থাকতে হবে)।"""
import getpass, sys
import db, security

def main(argv):
    if not argv or argv[0] not in ("users", "reset-password", "delete-user", "disable-2fa"):
        print(__doc__); return 1
    if argv[0] == "users":
        with db.conn() as c:
            for r in c.execute("SELECT id,username,created FROM users ORDER BY id"):
                print(r["id"], r["username"])
        return 0
    if len(argv) < 2: print("ইউজারনেম দিন"); return 1
    u = db.user_by_name(argv[1])
    if not u: print("এই ইউজারনেম পাওয়া যায়নি"); return 1
    if argv[0] == "disable-2fa":
        db.set_totp(u["id"], ""); print("দুই-ধাপ যাচাই বন্ধ করা হয়েছে।"); return 0
    if argv[0] == "reset-password":
        pw = getpass.getpass("নতুন পাসওয়ার্ড: ")
        p = security.password_problem(pw)
        if p: print(p); return 1
        with db.conn() as c:
            c.execute("UPDATE users SET pw_hash=? WHERE id=?", (security.hash_password(pw), u["id"]))
            c.execute("DELETE FROM sessions WHERE user_id=?", (u["id"],))     # পুরোনো লগইন বাতিল
        print("পাসওয়ার্ড বদলানো হয়েছে, সব পুরোনো লগইন বন্ধ।"); return 0
    if input("'%s' ও তার সব ডেটা মুছবেন? (yes লিখুন): " % u["username"]) == "yes":
        db.delete_user(u["id"]); print("মুছে ফেলা হয়েছে।")
    return 0

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
