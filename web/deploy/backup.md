# A copy of the web's database, every night

Chats in Primnox Web are in one Postgres at Supabase and nowhere else. `.github/workflows/web-backup.yml` copies it each night
at 03:17 UTC, seals the copy, puts it in a Cloudflare R2 bucket and keeps 14 days of them. It does nothing until you switch
it on.

**What is in it**: accounts (addresses and password hashes, as Supabase keeps them), roles, and the chats, which the browsers
sealed already. **What isn't**: attached files, and the rows of the two beta escrow tables, whose copies people are told are
deleted when they switch escrow off.

A chat somebody deletes stays in the sealed copies for up to 14 days. `documentation/pages/web.md` says so; change it there when
you change it here.

## Switch it on

1. **A key.** On your own computer: `age-keygen -o primnox-web-backup.key` ([age](https://github.com/FiloSottile/age)). It
   prints a public half, `age1…`. Keep the file where you keep the updater's key, and not in this repository: without it no
   copy can be opened, by anybody.
2. **A bucket** of its own in Cloudflare R2, not the one for attachments, and an API token with **Object Read & Write** on that
   bucket only.
3. In the repository, **Settings › Secrets and variables › Actions**:

   | Secrets | |
   |---|---|
   | `BACKUP_DATABASE_URL` | Supabase › Connect › **Session pooler**, with the password. Not the direct address: GitHub's machines have no IPv6 |
   | `BACKUP_R2_ACCESS_KEY_ID`, `BACKUP_R2_SECRET_ACCESS_KEY` | From the token |

   | Variables | |
   |---|---|
   | `BACKUP_AGE_RECIPIENT` | The public half, `age1…` |
   | `BACKUP_R2_ACCOUNT_ID`, `BACKUP_R2_BUCKET` | From Cloudflare |
   | `WEB_BACKUP` | `on` |

4. **Actions › Web backup › Run workflow**, and look in the bucket for two files of today.
5. Put that copy back once, as below, into a throwaway project. Then you know that it works with yours.

GitHub writes to you when a night fails. It also stops running workflows on a timer after 60 days in which nothing happened in
the repository, and writes about that too.

## Put a copy back

Into a **new** Supabase project; `restore.sh` refuses one that has accounts or tables already. It needs `psql`, `pg_restore` (17 or
newer) and `age`.

```bash
export RESTORE_DATABASE_URL='postgresql://…'          # the new project, Session pooler
export BACKUP_AGE_KEY=~/primnox-web-backup.key
web/deploy/restore.sh ~/Downloads/primnox-web-2026-12-26T031700Z
```

Then, by hand, what a copy of the tables can't carry:

1. In the SQL editor: migrations `0007_storage.sql` and the parts of `0013_room_for_direct_writes.sql` about `storage.objects` (who may
   read which attachment), and `alter publication supabase_realtime add table events;`.
2. The sign-in settings: `web/supabase/config.jsonc` and `templates/`.
3. The new project's addresses and keys in both Render services. Everybody signs in again; their passphrases still open
   their chats.

`backup.test.sh` does the round trip on a Postgres of its own, with the real migrations, at every push.
