"""Makes the key that turns the reminders on, as the line for .env. Make it once: with
another key, every device has to be registered again.

python -m aiberfinance.reminders
"""

import base64

from cryptography.hazmat.primitives.asymmetric import ec


def main() -> None:
    number = ec.generate_private_key(ec.SECP256R1()).private_numbers().private_value
    key = base64.urlsafe_b64encode(number.to_bytes(32, "big")).rstrip(b"=").decode()
    print(f"AIBERFINANCE_PUSH_PRIVATE_KEY={key}")


if __name__ == "__main__":
    main()
