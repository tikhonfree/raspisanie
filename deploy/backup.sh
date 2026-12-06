#!/bin/sh
# Резервная копия базы раз в сутки (и сразу при запуске). Хранится KEEP_DAYS дней в папке backups.
set -u
while true; do
  f="/backups/raspisanie_$(date +%Y-%m-%d_%H%M).sql.gz"
  if pg_dump -h db -U raspisanie -d raspisanie --clean --if-exists | gzip > "$f.tmp"; then
    mv "$f.tmp" "$f"
    echo "backup ok: $f"
  else
    rm -f "$f.tmp"
    echo "backup FAILED"
  fi
  find /backups -name 'raspisanie_*.sql.gz' -mtime +"${KEEP_DAYS:-14}" -delete
  sleep 86400
done
