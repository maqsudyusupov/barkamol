# «Biletlar - 2026» ni o'rnatish (versiya 2.11.0)

## Serverda (Linux)
    sudo bash /opt/barkamol/current/deploy/update.sh barkamol-2.11.0.zip
    cp prava_content_only.zip /tmp/ && chmod 644 /tmp/prava_content_only.zip
    sudo bash -c 'set -a; . /etc/barkamol.env; set +a; cd /opt/barkamol/current/backend && runuser -u barkamol -- /opt/barkamol/venv/bin/python -m app.pack_import /tmp/prava_content_only.zip'

## Kompyuterda (sinov uchun)
    cd backend
    python -m app.pack_import C:\yo'l\prava_content_only.zip

Kutiladigan natija: 1120 savol, 112 bilet, 767 rasmli savol. Qayta ishga tushirish xavfsiz.

## Manbadagi kamchiliklar (tekshirib chiqing)
- Rasm fayli arxivda yo'q yoki mos emas: #266, 271, 311, 329, 330, 371, 458, 545, 963, 1039, 1101
- Manbada «default.jpg» (bezak rasm) ko'rsatilgan, lekin mos rasm topilib biriktirildi: #685, 913, 1064, 1065 — ko'z bilan tasdiqlang
