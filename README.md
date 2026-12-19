<p align="center"><img src="assets/keylock.png" width="88" alt="QRchik"></p>

# QRchik — Offline TOTP authenticator for Windows

**[Download for Windows x64](https://github.com/0x-John/QRchik/releases/latest/download/QRchik-1.0.0-Setup-x64.exe)** · [Release notes and SHA-256](https://github.com/0x-John/QRchik/releases/latest) · [Русская версия](README.ru.md)

QRchik generates one-time passwords for two-factor authentication (2FA) on Windows 10 and 11. Import accounts from Google Authenticator, scan a QR code directly on your screen, or enter a setup key. Your TOTP keys stay in a local encrypted vault. No QRchik account or internet connection is required to generate codes.

**КуАрчик** — офлайн-аутентификатор для Windows с импортом из Google Authenticator, сканированием QR-кодов с экрана и зашифрованными резервными копиями. [Инструкция на русском](README.ru.md)

![QRchik for Windows displaying six demo accounts, searchable groups and TOTP countdowns](docs/qrchik-en.png)

*The screenshot uses generated demo keys and fictional accounts.*

## Install and add an account

1. Download the Windows x64 installer from [GitHub Releases](https://github.com/0x-John/QRchik/releases/latest). The installer is unsigned. Compare its SHA-256 hash with the published checksum before running it.
2. Create a master password of at least 12 characters. Keep it somewhere safe. There is no password reset service.
3. Open a service’s two-factor authentication settings. In QRchik, choose **Add → Select screen area** and drag around the entire QR code. Press Esc to cancel. Screen selection does not write an image to disk or the clipboard.
4. Review the account, choose a group and confirm. Enter the displayed code on the service’s website to finish setup.

You can also paste a QR image or an `otpauth://` link with **Ctrl+V**, drop image files into the Add dialog, scan with a webcam, or enter a Base32 key manually. Pasting leaves your original clipboard contents in place.

## Transfer from Google Authenticator

On your phone, open **Transfer accounts → Export accounts**. In the Windows app, open **Add** and scan the QR codes with your webcam or load local images. If Google shows several codes, add all parts of the same export in one dialog. Check the preview and confirm.

This is a one-time transfer. Later changes do not sync automatically. To copy an individual account back to your phone, open the account menu and choose **Export QR**. Keep the original account until you have verified that the codes match. QRchik is an independent project with no affiliation to Google.

## Manage your 2FA codes

| Task | How it works |
| --- | --- |
| Find and copy | Press **Ctrl+K**, search by service, account or group, select with the arrow keys and press **Enter**. |
| Organize | Use groups, favorites, recently used accounts, manual ordering, name or date sorting, and bulk actions. |
| Lock the vault | Press **Ctrl+L** or set an idle timeout. Set clipboard clearing to 5, 10, 15 or 30 seconds. |
| Back up | Save a password-encrypted backup of accounts and groups. Interface preferences stay on the PC. |

## Storage and compatibility

- TOTP supports 6 or 8 digits, SHA-1, SHA-256 and SHA-512. Counter-based HOTP is unsupported. Check the PC clock if codes differ.
- The current vault format uses AES-256-GCM and Argon2id with 256 MiB of memory and three passes. See [vault.py](keylock/vault.py).
- Upgrading from a preview build? Close the app and install in the same folder. The executable remains `Keylock.exe` and the installed profile stays in `%LOCALAPPDATA%\Keylock\data`. Uninstalling preserves the profile.

Never post a real setup QR code, secret key, vault or backup in a GitHub issue. Use the built-in demo for screenshots.

## Build and test

Use Python 3.12 x64 on Windows. The installer build uses Inno Setup 7.1.0. See [build instructions](BUILD.md) and [pinned dependencies](requirements-lock.txt).

```powershell
py -3.12 -m venv ..\venv
$py = "..\venv\Scripts\python.exe"
& $py -m pip install -r requirements-lock.txt
& $py -m pytest -q
& $py main.py --design-demo
```

## License

QRchik is licensed under [GNU GPL v3.0 only](LICENSE), without warranty. See [third-party notices](THIRD_PARTY_NOTICES.md) for bundled libraries and fonts.

