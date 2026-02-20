import csv
import os
import sys
import time
import random
from dataclasses import dataclass
from typing import Iterable, List, Optional

import requests
from dotenv import load_dotenv


@dataclass
class Guest:
    id: str
    name: str
    phone: str
    attending: str
    guests_count: Optional[int]


def load_env(key: str, default: Optional[str] = None) -> str:
    value = os.getenv(key, default)
    if value is None:
        raise RuntimeError(f"Missing required environment variable: {key}")
    return value


def read_confirmed_guests(csv_path: str) -> List[Guest]:
    confirmed: List[Guest] = []
    with open(csv_path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            attending = (row.get("Attending") or "").strip().lower()
            if attending != "yes":
                continue
            guests_field = row.get("Guests")
            try:
                guests_count = int(guests_field) if guests_field and guests_field.strip() else None
            except ValueError:
                guests_count = None
            confirmed.append(
                Guest(
                    id=(row.get("ID") or "").strip(),
                    name=(row.get("Name") or "").strip(),
                    phone=(row.get("Phone") or "").strip(),
                    attending=attending,
                    guests_count=guests_count,
                )
            )
    return confirmed


def load_sent_numbers(log_path: str) -> set:
    sent = set()
    if not log_path:
        return sent
    if not os.path.exists(log_path):
        return sent
    try:
        with open(log_path, newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                status = (row.get("status") or "").strip().upper()
                phone = (row.get("normalized_phone") or "").strip()
                if status == "SENT" and phone:
                    sent.add(phone)
    except Exception:
        # If log is malformed, ignore and proceed without preloaded set
        return set()
    return sent


def append_log(log_path: str, row: dict) -> None:
    if not log_path:
        return
    file_exists = os.path.exists(log_path)
    fieldnames = [
        "timestamp",
        "name",
        "normalized_phone",
        "status",
        "message_id",
        "template_name",
        "template_lang",
        "error_code",
        "error_detail",
    ]
    try:
        with open(log_path, "a", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            if not file_exists:
                writer.writeheader()
            writer.writerow({k: row.get(k, "") for k in fieldnames})
    except Exception:
        pass


def normalize_ke_phone(phone: str) -> Optional[str]:
    # Keep digits only
    digits = "".join(ch for ch in phone if ch.isdigit())
    if not digits:
        return None
    # Handle Kenyan numbers: 07XXXXXXXX, 01XXXXXXXX, 7XXXXXXXX, 1XXXXXXXX, 2547XXXXXXXX, +2547XXXXXXXX
    if digits.startswith("0") and len(digits) == 10:
        return "+254" + digits[1:]
    if digits.startswith("7") and len(digits) == 9:
        return "+254" + digits
    if digits.startswith("1") and len(digits) == 9:
        return "+254" + digits
    if digits.startswith("254") and len(digits) == 12:
        return "+" + digits
    if digits.startswith("254") and len(digits) == 13 and phone.strip().startswith("+"):
        return "+" + digits  # already in +254...
    # Fallback: if it already starts with + and has 12-15 digits total
    if phone.strip().startswith("+") and 10 <= len(digits) <= 15:
        return phone.strip()
    return None


def build_confirmation_message(name: str) -> str:
    first_name = name.split()[0] if name else "Sasa" 
    # Cocky, funny Sheng confirmation
    return (
        f"{first_name}, tumeskama RSVP yako bana! 😎\n"
        f"Umeconfirm kuingia matrimoni, form ni safi kabisa. 🥳\n"
        f"Tuko radar, vitu ziko set — usijali, seat yako iko booked. 💺✨\n"
        f"Kama kuna mabadilisho, tupigie signal mapema. Asante sana! 🙏"
    )


def send_whatsapp_text(
    access_token: str,
    phone_number_id: str,
    to_e164: str,
    body: str,
) -> requests.Response:
    url = f"https://graph.facebook.com/v21.0/{phone_number_id}/messages"
    headers = {
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json",
    }
    payload = {
        "messaging_product": "whatsapp",
        "to": to_e164,
        "type": "text",
        "text": {"body": body},
    }
    resp = requests.post(url, headers=headers, json=payload, timeout=30)
    return resp


def send_whatsapp_template(
    access_token: str,
    phone_number_id: str,
    to_e164: str,
    template_name: str,
    language_code: str,
    name_param: str,
) -> requests.Response:
    url = f"https://graph.facebook.com/v21.0/{phone_number_id}/messages"
    headers = {
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json",
    }
    payload = {
        "messaging_product": "whatsapp",
        "to": to_e164,
        "type": "template",
        "template": {
            "name": template_name,
            "language": {"code": language_code},
            "components": [
                {
                    "type": "body",
                    "parameters": [
                        {"type": "text", "text": name_param}
                    ],
                }
            ],
        },
    }
    resp = requests.post(url, headers=headers, json=payload, timeout=30)
    return resp


def iter_limited(items: Iterable[Guest], limit: Optional[int]) -> Iterable[Guest]:
    if limit is None or limit < 0:
        yield from items
        return
    count = 0
    for it in items:
        if count >= limit:
            break
        yield it
        count += 1


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="Send RSVP confirmations via WhatsApp Cloud API")
    parser.add_argument("--csv", default="wedding-rsvps.csv", help="Path to RSVPs CSV file")
    parser.add_argument("--dry-run", action="store_true", help="Do not send, only print what would be sent")
    parser.add_argument("--limit", type=int, default=None, help="Max messages to send in this run")
    parser.add_argument("--delay", type=float, default=0.8, help="Seconds to sleep between sends")
    parser.add_argument("--template-name", default=os.getenv("WHATSAPP_TEMPLATE_NAME", ""), help="Use a preapproved template name (if set, template will be used)")
    parser.add_argument("--template-lang", default=os.getenv("WHATSAPP_TEMPLATE_LANG", "en"), help="Template language code, e.g., en, en_US, en_GB, sw")
    parser.add_argument("--use-text", action="store_true", help="Force plain text message instead of template")
    parser.add_argument("--shuffle", action="store_true", help="Randomize order of sends")
    parser.add_argument("--min-delay", type=float, default=None, help="Min seconds between sends (overrides --delay if set)")
    parser.add_argument("--max-delay", type=float, default=None, help="Max seconds between sends (overrides --delay if set)")
    parser.add_argument("--pause-every", type=int, default=None, help="After N processed messages, take a longer pause")
    parser.add_argument("--pause-min", type=float, default=5.0, help="Min seconds for longer pause")
    parser.add_argument("--pause-max", type=float, default=12.0, help="Max seconds for longer pause")
    parser.add_argument("--skip-sent", action="store_true", help="Skip numbers that appear as SENT in the log file")
    parser.add_argument("--log-file", default="sent-log.csv", help="Path to append per-send results (CSV)")
    parser.add_argument("--dedupe", action="store_true", help="Within this run, skip duplicate normalized numbers")
    parser.add_argument("--per-hour", type=int, default=None, help="Continuous mode: send up to N messages per interval")
    parser.add_argument("--interval-minutes", type=float, default=60.0, help="Interval length in minutes when using --per-hour")
    parser.add_argument("--until-complete", action="store_true", help="With --per-hour, keep running until all eligible guests are processed")
    args = parser.parse_args()

    load_dotenv(override=False)

    guests = read_confirmed_guests(args.csv)
    if not guests:
        print("No confirmed guests found (Attending == 'yes').")
        return

    if args.shuffle:
        random.shuffle(guests)

    access_token = os.getenv("WHATSAPP_TOKEN", "")
    phone_number_id = os.getenv("WHATSAPP_PHONE_NUMBER_ID", "")

    if not args.dry_run and (not access_token or not phone_number_id):
        print("Missing WHATSAPP_TOKEN or WHATSAPP_PHONE_NUMBER_ID. Use --dry-run to preview.")
        sys.exit(2)

    sent = 0
    skipped = 0
    failures = 0
    total_processed = 0

    def send_one(guest, normalized):
        nonlocal sent, skipped, failures, total_processed
        message = build_confirmation_message(guest.name)
        if args.dry_run:
            if args.use_text or not args.template_name:
                print(f"DRY RUN [TEXT] -> to={normalized} name={guest.name} msg=\n{message}\n---")
            else:
                first_name = guest.name.split()[0] if guest.name else "Sasa"
                print(f"DRY RUN [TEMPLATE:{args.template_name}/{args.template_lang}] -> to={normalized} params=[{first_name}]\n---")
            sent += 1
            return
        try:
            if args.use_text or not args.template_name:
                resp = send_whatsapp_text(access_token, phone_number_id, normalized, message)
            else:
                first_name = guest.name.split()[0] if guest.name else "Sasa"
                resp = send_whatsapp_template(
                    access_token,
                    phone_number_id,
                    normalized,
                    args.template_name,
                    args.template_lang,
                    first_name,
                )
            if 200 <= resp.status_code < 300:
                msg_id = ""
                try:
                    data = resp.json()
                    if isinstance(data, dict):
                        messages = data.get("messages") or []
                        if messages and isinstance(messages, list) and isinstance(messages[0], dict):
                            msg_id = messages[0].get("id", "")
                except Exception:
                    pass
                print(f"SENT: {guest.name} -> {normalized}")
                append_log(
                    args.log_file,
                    {
                        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
                        "name": guest.name,
                        "normalized_phone": normalized,
                        "status": "SENT",
                        "message_id": msg_id,
                        "template_name": args.template_name if not args.use_text else "",
                        "template_lang": args.template_lang if not args.use_text else "",
                        "error_code": "",
                        "error_detail": "",
                    },
                )
                sent += 1
            else:
                err_code = str(resp.status_code)
                err_detail = resp.text[:500]
                print(f"ERROR {resp.status_code}: {guest.name} -> {normalized} | {resp.text}")
                append_log(
                    args.log_file,
                    {
                        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
                        "name": guest.name,
                        "normalized_phone": normalized,
                        "status": "ERROR",
                        "message_id": "",
                        "template_name": args.template_name if not args.use_text else "",
                        "template_lang": args.template_lang if not args.use_text else "",
                        "error_code": err_code,
                        "error_detail": err_detail,
                    },
                )
                failures += 1
        except Exception as e:
            print(f"EXCEPTION sending to {guest.name} -> {normalized}: {e}")
            append_log(
                args.log_file,
                {
                    "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
                    "name": guest.name,
                    "normalized_phone": normalized,
                    "status": "EXCEPTION",
                    "message_id": "",
                    "template_name": args.template_name if not args.use_text else "",
                    "template_lang": args.template_lang if not args.use_text else "",
                    "error_code": "",
                    "error_detail": str(e)[:500],
                },
            )
            failures += 1

        # Per-message sleep and periodic pause
        if args.min_delay is not None and args.max_delay is not None and args.max_delay >= args.min_delay:
            sleep_s = random.uniform(args.min_delay, args.max_delay)
        else:
            sleep_s = max(0.0, args.delay)
        time.sleep(sleep_s)

        nonlocal total_processed
        total_processed += 1
        if args.pause_every and args.pause_every > 0 and (total_processed % args.pause_every) == 0:
            pmn = args.pause_min if args.pause_min is not None else 5.0
            pmx = args.pause_max if args.pause_max is not None else 12.0
            if pmx >= pmn:
                time.sleep(random.uniform(pmn, pmx))

    if args.per_hour:
        total_target = args.limit if args.limit and args.limit > 0 else None
        sent_total = 0
        while True:
            batch_start = time.time()
            # Refresh already_sent view from log for each interval
            already_sent = load_sent_numbers(args.log_file) if args.skip_sent else set()
            # Build candidates list
            candidates = []
            seen_in_run = set() if args.dedupe else None
            for g in guests:
                normalized = normalize_ke_phone(g.phone)
                if not normalized:
                    continue
                if args.skip_sent and normalized in already_sent:
                    continue
                if args.dedupe and seen_in_run is not None:
                    if normalized in seen_in_run:
                        continue
                    seen_in_run.add(normalized)
                candidates.append((g, normalized))
            if args.shuffle:
                random.shuffle(candidates)

            # Determine batch size for this interval
            batch_quota = args.per_hour
            if total_target is not None:
                remaining_allowed = max(0, total_target - sent_total)
                batch_quota = min(batch_quota, remaining_allowed)

            if batch_quota <= 0 or not candidates:
                print(f"Done. sent={sent} skipped={skipped} failures={failures}")
                break

            # Send this interval's batch
            processed_now = 0
            for (g, norm) in candidates:
                if processed_now >= batch_quota:
                    break
                send_one(g, norm)
                processed_now += 1
                sent_total += 1

            # Decide whether to continue
            if not args.until_complete and processed_now >= batch_quota:
                print(f"Interval complete. sent_now={processed_now} sent_total={sent} skipped={skipped} failures={failures}")
                print(f"Done. sent={sent} skipped={skipped} failures={failures}")
                break

            # Sleep until next interval boundary
            elapsed = time.time() - batch_start
            interval_s = max(0.0, (args.interval_minutes or 60.0) * 60.0)
            sleep_left = max(0.0, interval_s - elapsed)
            if sleep_left > 0:
                time.sleep(sleep_left)
        return

    # One-shot mode (original loop)
    already_sent = load_sent_numbers(args.log_file) if args.skip_sent else set()
    seen_in_run = set() if args.dedupe else None

    for guest in iter_limited(guests, args.limit):
        normalized = normalize_ke_phone(guest.phone)
        if not normalized:
            skipped += 1
            print(f"SKIP: {guest.name} | raw={guest.phone} -> invalid phone")
            continue
        if args.dedupe and seen_in_run is not None:
            if normalized in seen_in_run:
                print(f"SKIP DUP: {guest.name} -> {normalized}")
                skipped += 1
                continue
            seen_in_run.add(normalized)
        if args.skip_sent and normalized in already_sent:
            print(f"SKIP ALREADY_SENT: {guest.name} -> {normalized}")
            skipped += 1
            continue
        send_one(guest, normalized)

    print(f"Done. sent={sent} skipped={skipped} failures={failures}")


if __name__ == "__main__":
    main()


