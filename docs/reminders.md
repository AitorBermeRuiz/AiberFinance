# Reminders

At 08:00 and 18:00, Madrid time, while the Inbox is not empty, the service sends a reminder to every device that asked for them. It says how many things wait and nothing else, so a locked screen shows no amount and no name. Tapping it opens the Inbox, and the app's icon carries the same number.

On the last day of the month at 18:00, when there is surplus, a second one says the month, the amount and the expected payments already taken off it, and warns that it may change while some bank account or credit card has no statement up to that day. **This one does show an amount and names on a locked screen**: to avoid it, hide the app's notification previews in the device's settings. Tapping it opens the Budget at that month. It is sent once a month, and the service remembers the figure: when a later upload squares the month and the surplus is another, the upload's summary says both.

## Turn them on

1. Make the key, once, on your own computer. It prints a line for `.env`:

   ```sh
   cd service
   uv run python -m aiberfinance.reminders
   ```

2. Give the service these settings. In the containers both go in `.env`, and `make containers-up` takes them. On a server that has no `Makefile`, run this in the folder that holds `.env`: `docker compose -p aiberfinance --env-file .env -f deploy/compose.yaml up --detach --wait`.

   | Variable | What it sets |
   |---|---|
   | `AIBERFINANCE_PUSH_PRIVATE_KEY` | The Web Push (VAPID) private key. It is a secret. Without it the service starts, sends nothing and logs `Reminders are off`, and the switch in the app is dimmed. With a value that is not such a key it does not start. |
   | `AIBERFINANCE_PUSH_CONTACT` | Your email address. The browsers' push services ask every sender for one, and it goes to them with each reminder. With a key and no address the service does not start. |

3. On each device, open the app over HTTPS, which the browsers require for reminders, and turn on the switch in Ajustes, Recordatorios. On the iPhone the app has to be installed first (Share, Add to Home Screen) and opened from its icon: Safari's own tabs cannot receive reminders. The browser asks for permission once.

Keep the key: with a new one, or with the app under another address, every device has to turn its switch on again.

## How they travel

The service encrypts what a reminder says for each device and hands it to the push service of its browser: Apple's, Google's, Mozilla's or Microsoft's. That company sees which device a message is for, when, and your contact address, but not what it says. The service needs to reach the internet for this, and registers no address outside those companies.

## When one does not arrive

- The service was down at the hour, or could not reach the push service: that reminder is lost, and the next one comes at its hour. For the surplus that is the next month's; the Budget shows the figure at any time. The log says `A reminder did not go out` and why; `the push service answered 403` points to the key or the contact.
- The device was off: its push service keeps the reminder for nine hours, and the surplus's for three days.
- The switch is off again: the browser reported the device expired, as when the app is reinstalled, and the service removed it. Turn it on again.

The number on the icon changes with each reminder and when the app is opened, so on one device it stays the same after the Inbox is emptied on another.
