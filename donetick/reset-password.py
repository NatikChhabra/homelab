"""Set a new Donetick password. Run: python reset-password.py   (typed text stays hidden)"""
import bcrypt, getpass, shutil, sqlite3, subprocess, sys, time, urllib.request
DB = 'C:/ServerData/Donetick/data/donetick.db'
USER = sqlite3.connect(f'file:{DB}?mode=ro', uri=True).execute('select username from users order by id limit 1').fetchone()[0]  # the one account
COMPOSE = ['docker', 'compose', '-f', 'C:/ServerData/Stacks/donetick/docker-compose.yml']

def set_password(db, pw):
    h = bcrypt.hashpw(pw.encode(), bcrypt.gensalt(10, prefix=b'2a')).decode()
    c = sqlite3.connect(db)
    n = c.execute('update users set password=? where username=?', (h, USER)).rowcount
    if n != 1: c.rollback(); c.close(); sys.exit(f'Expected 1 account, found {n}. Nothing changed.')
    c.commit(); c.close()

def main():
    while True:
        pw = getpass.getpass('New Donetick password (hidden, 8-45 characters): ')
        if not 8 <= len(pw) <= 45 or len(pw.encode()) > 72: print('Must be 8 to 45 characters.'); continue
        if pw == getpass.getpass('Type it again: '): break
        print('They did not match, try again.')
    subprocess.run(COMPOSE + ['stop'], check=True)
    try:
        shutil.copy2(DB, DB + time.strftime('.bak-%Y%m%d-%H%M%S'))
        set_password(DB, pw)
    finally:
        subprocess.run(COMPOSE + ['up', '-d'], check=True)
    for _ in range(30):
        try: urllib.request.urlopen('http://127.0.0.1:2021/', timeout=3); break
        except OSError: time.sleep(1)
    else: sys.exit('Password changed, but Donetick is not answering yet.')
    print(f'Done. Log in as "{USER}" with your new password.')

if __name__ == '__main__': main()
