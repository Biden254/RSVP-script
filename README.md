# Wedding RSVP WhatsApp Sender

This script sends a confirmation WhatsApp message to all guests who RSVP'd "yes" in `wedding-rsvps.csv` using the WhatsApp Cloud API (Meta).

## Files
- `send_rsvp_confirmations.py` – main script.
- `wedding-rsvps.csv` – your RSVP data. Required headers: `ID,Name,Phone,Attending,Guests,...` Only `Attending == yes` rows are sent.
- `.env` – WhatsApp credentials and options.
- `requirements.txt` – Python dependencies.

## Prerequisites
- Python 3.9+ (Windows PowerShell)
- A WhatsApp Cloud API setup with a Business Phone Number

## 1) Get WhatsApp Cloud API credentials (Meta)
1. Go to https://developers.facebook.com -> My Apps -> Create App -> Select "Other" -> "Business".
2. In the app, Add product -> WhatsApp -> Complete "API Setup".
3. In WhatsApp -> API Setup:
   - Note your **Phone Number ID** (this goes into `WHATSAPP_PHONE_NUMBER_ID`).
   - Use the temporary **Access Token** to test. For production, create a long-lived token:
     - Go to https://business.facebook.com/settings -> Users -> System Users -> Add.
     - Create a System User (type: Admin), then Generate new token for your app with scopes:
       - `whatsapp_business_messaging`
       - `whatsapp_business_management`
     - Copy the token into `WHATSAPP_TOKEN`.

Important: In Development mode, you can only message phone numbers added as "Test numbers" under WhatsApp -> API Setup. To message anyone, switch to Live mode, verify your Business, add a payment method, and use a pre-approved message template.

## 2) Create/approve a template (recommended)
For outbound messages to contacts who haven’t messaged you in the last 24 hours, you must use a template.
- In WhatsApp -> Message Templates -> Create Template.
- Example:
  - Name: `rsvp_confirmation`
  - Category: Utility
  - Language: `en` (or `sw`)
  - Body: `{{1}}, tumeskama RSVP yako bana! 😎\nUmeconfirm kuingia matrimoni, form ni safi kabisa. 🥳\nTuko radar, vitu ziko set — usijali, seat yako iko booked. 💺✨\nKama kuna mabadilisho, tupigie signal mapema. Asante sana! 🙏`
  - Variable `{{1}}` will be guest first name.
- Put the name and language into `.env` as `WHATSAPP_TEMPLATE_NAME` and `WHATSAPP_TEMPLATE_LANG`.

If you prefer free-form text (no template), you can only send to users with an open 24-hour session; otherwise Meta will reject the message.

## 3) Configure `.env`
Edit `.env`:

```
WHATSAPP_TOKEN=YOUR_LONG_LIVED_TOKEN_HERE
WHATSAPP_PHONE_NUMBER_ID=YOUR_PHONE_NUMBER_ID
WHATSAPP_TEMPLATE_NAME=rsvp_confirmation
WHATSAPP_TEMPLATE_LANG=en
```

## 4) Install dependencies
From the project directory in PowerShell:

```
pip install -r requirements.txt
```

(Optional) Use a virtual environment if you prefer.

## 5) Dry-run first
Preview the messages without sending anything:

```
python send_rsvp_confirmations.py --dry-run --limit 5
```

- Add `--use-text` to preview plain text instead of template.
- Adjust `--csv` if your file name/path differs.

## 6) Send messages
When ready, remove `--dry-run`:

- Using a template (recommended):
```
python send_rsvp_confirmations.py --limit 20
```

- Force plain text:
```
python send_rsvp_confirmations.py --use-text --limit 20
```

Useful flags:
- `--delay 0.8` seconds between sends (default). Increase if you hit rate limits.
- `--limit` to send in small batches.

## CSV format expectations
- Required columns: `Name`, `Phone`, `Attending`.
- `Attending` must equal `yes` (case-insensitive) to be sent.
- Kenyan numbers are normalized: accepts `07...`, `01...`, `7...`, `1...`, `2547...`, `+2547...`.

## Troubleshooting
- 401/403 errors: invalid/expired token or insufficient permissions.
- 400 errors: wrong `phone_number_id`, invalid `to` number format, or trying to send non-template messages outside the 24h window.
- Development mode: add recipient as a test number, or switch to Live and use templates.
- Check responses printed by the script for details.

## Safety
Use `--dry-run` first. Test with a single known number before broad send. Respect rate limits and privacy.
