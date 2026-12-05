\# MarketStar — CAPSTONE 02 Retail



سامانه هوشمند پیش‌بینی و تحلیل عملکرد فروش — آکادمی همراه اول.



\## معماری

CSV/JSONL → Raw → Staging → Star Schema → API



\## اجرا



\### پیش‌نیاز

\- Docker Desktop

\- Python 3.11+



\### راه‌اندازی دیتابیس

cd docker

docker compose up -d



\### نصب پکیج‌ها

python -m venv .venv

.venv\\Scripts\\Activate.ps1

pip install -r requirements.txt



\### بارگذاری داده dev

python scripts/load\_raw.py dev --dbname retail\_oltp

python scripts/load\_staging.py --dbname retail\_oltp

python scripts/load\_star.py --dbname retail\_oltp



\### بارگذاری داده standard

python scripts/load\_raw.py standard --dbname retail\_oltp\_standard

python scripts/load\_staging\_fast.py --dbname retail\_oltp\_standard

python scripts/load\_star\_fast.py --dbname retail\_oltp\_standard



\### اجرای API

uvicorn api.main:app --host 0.0.0.0 --port 8000



\- Swagger: http://localhost:8000/docs

\- Health: http://localhost:8000/health



\## نتایج کلیدی

\- تطبیق مالی dev: 108,888,240

\- تطبیق مالی standard: 43,330,590,850

\- Fixture: 1 valid, 1 duplicate, 3 rejected

\- SCD2: بدون همپوشانی

