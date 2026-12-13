# Testing Guardian: what you need to know

Thank you for trying Guardian. This page is everything a tester needs. It takes about five
minutes to read.

## What it is

Guardian is a small helper for Macs that slow down under heavy use: AI apps like ChatGPT and
Claude, lots of browser tabs, video calls. It watches memory and disk space, tells you in plain
words what is going on, and can fix the safe things itself. It lives in the menu bar at the top
of the screen as a small shield.

## Installing it

1. Download **Guardian.dmg** from
   [the release page](https://github.com/jpenzell/laptop-guardian/releases/latest).
2. Open it and drag **Guardian** into the **Applications** folder. Don't open it from the
   disk image window; Guardian will ask you to move it first. If macOS asks for an
   administrator's password and you don't have one (a work or family Mac set up for you),
   make a folder called **Applications** inside your home folder and put Guardian there
   instead; it works the same.
3. Open Guardian from Applications. It asks one question: fix safe things on its own, or only
   tell you. **Only tell me** is the safe start; you can change it later in the shield's Settings.
4. If macOS says Guardian needs Apple's **Command Line Tools**, click **Install** in the
   window macOS shows. It is a free download from Apple that takes a few minutes and may ask
   for your Mac's password. Then open Guardian again.

A shield appears in the menu bar. Click it any time to see how your Mac is doing.

**Optional, if you use Chrome:** Guardian's Chrome extension puts tabs you are done with to
sleep, which helps a lot on a Mac with 8 GB of memory. About ten minutes after you install
Guardian, the shield's menu offers **This Mac's Guardian → Add the Chrome extension…**. It
opens Chrome's Extensions page, the extension's folder and a window with the three steps
(turn on Developer mode, click Load unpacked, pick the folder). Guardian keeps it up to date
after that. Chrome calls it a developer extension because it is not in the Chrome Web Store
during the beta. It never puts a tab to sleep while something typed there is unsent. Closing
old tabs into bookmarks ("parking") is off unless you turn it on in the extension's settings.

Guardian works on macOS 12 or newer, on both Apple silicon and Intel Macs.

## What it does to your Mac

If you chose **fix safe things on its own**, Guardian may:

- clear caches that apps rebuild by themselves (browser caches, app caches);
- delete log files older than a month;
- empty things that have been in the Trash for more than a month;
- close helper programs that an app left running and nobody is using;
- put browser tabs you are done with to sleep (only if you add its Chrome extension).

It always **asks first** before it:

- quits and reopens an AI app that has grown too big;
- moves any of your folders to an external drive.

It **never** deletes your documents, photos, downloads or conversations, and it never runs
as an administrator.

If you chose **only tell me**, it does none of the above by itself. It only tells you, and
each fix is one click in the shield's menu.

## Pausing, turning it off, removing it

All of these are in the shield's menu:

- **Pause**: no notifications and no actions for 30 minutes, an hour, 3 hours or until
  tomorrow. It resumes by itself. If you added the Chrome extension, it keeps putting tabs to
  sleep during a pause; turn it off on Chrome's Extensions page if you want tabs left alone.
- **This Mac's Guardian → Turn Guardian off…**: stops it completely and keeps your settings.
  Open Guardian from Applications to turn it back on.
- **This Mac's Guardian → Uninstall Guardian…**: removes Guardian and everything it keeps on
  your Mac, and puts the app in the Trash. Your own files are untouched. If Guardian ever moved
  folders to a drive, a dated copy of the list of them is saved in your Documents folder. If you
  added the Chrome extension, remove it on Chrome's Extensions page (chrome://extensions).

If an update ever leaves the shield saying Guardian isn't running, choose **Go back to the
previous version…** in its menu. That puts back the version you had before.

## Telling us how it went

Use **This Mac's Guardian → Send feedback…** in the shield's menu. Type what happened, add
your email address if you would like a reply, and click **Send**. Before anything is sent you
can click **Show what is sent** to see exactly what goes.

The menu's bottom line shows Guardian's version and a short code for your Mac (for example
"Mac 1a2b3c4d"). If you write to us another way, mentioning that code helps us find your
reports.

If Guardian is not working at all, reply to the email or text that invited you.

## What is shared

Only two things ever leave your Mac, and both are your choice:

- the feedback notes you send;
- a once-a-day health summary, only if you say yes when Guardian asks (about an hour after
  you install it).

The summary has numbers about memory and disk, your Mac model and macOS version, and the
names of the biggest apps. It never includes file names, documents, browser history or
anything you typed in an app. The full list is in [PRIVACY.md](PRIVACY.md).

## Updates

When a new version is out, the shield shows **Update Guardian**. One click downloads it,
checks that it is the genuine signed version, installs it and restarts Guardian.

## What to expect

On a Mac with 8 GB of memory, ChatGPT, Microsoft Teams and Chrome together can use more
memory than the Mac has. Guardian makes that easier, but it cannot add memory. It is most
useful at telling you what is using it, and getting memory back from an app that has grown
over hours.

This is a test version. If something looks wrong, confusing or annoying, that is exactly what
we want to hear about.
