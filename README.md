# DrugVerify

A server-rendered Flask application for permanent drug-batch registration, QR verification, and audit reporting.

## Run locally

1. Create and activate a virtual environment:
   `python -m venv .venv`
   `.venv\Scripts\activate` (Windows) or `source .venv/bin/activate` (macOS/Linux)
2. Install dependencies: `pip install -r requirements.txt`
3. Start the app: `python app.py`
4. Open `http://127.0.0.1:5000`.

`drugverify.db` and sample data are created automatically on first run. Seed credentials:

- Manufacturer: `maker@greenlife.test` / `Maker123!`
- Admin: `admin@drugverify.local` / `Admin123!`

Set `SECRET_KEY`, `ADMIN_EMAIL`, and `ADMIN_PASSWORD` environment variables before deployment. QR URLs use the host serving the registration request; configure your production proxy/domain accordingly.

Drug and verification-log records are intentionally insert-only: the application exposes no update or delete endpoints for either table.

