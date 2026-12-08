# NAATI CCL course page for edubenchmark.com

Content for a new page at **`/course/naati`** on edubenchmark.com, next to `/course/oet`. There is no header or
footer here: the site's developer adds this content to a page that already has the site's usual head, header and
footer (the same setup as `/course/oet`). The markup and class names match the OET course page, so the site's
existing stylesheets style it. Only one small CSS file and one JS file are new.

## Files

| File | Where it goes |
|---|---|
| `course/naati-head.php` | Inside `<head>`: title, meta tags, canonical URL, the link to `naaticourse.css` and the FAQ structured data. |
| `course/naati-content.php` | Between the site's header and footer: title bar, jump links, top box, feature list, plans, FAQ. |
| `course/css/naaticourse.css` | Upload to `/course/css/`. The few styles that differ from the OET page (three plan columns, the sound-wave mark). |
| `course/js/naaticourse.js` | Upload to `/course/js/`. Rows that open and close, the sticky bar, jump links and live prices. The content file already loads it. |

The page expects what `/course/oet` already loads: Bootstrap 3 (`/css/bootstrap.min.css`, `/js/bootstrap.min.js`),
`/css/assets/stylehome61new.css`, `/css/price-button.css`, `/course/css/oetcourse2.min.css`, Font Awesome and
jQuery. It uses the OET page's icons from `/images/icon/course/`. It works with jQuery loaded at the bottom of the
page, as the site does now.

## Setup

1. **App address.** At the top of `naati-content.php`, set `$naatiApp` to wherever the NAATI app runs:
   `https://naati.edubenchmark.com` (the default) or `https://edubenchmark.com/naati`. The Sign Up buttons, the
   free-dialogue button and the live prices all use it.
2. **Live prices.** The plan prices come from the app (`/api/public/plans`), so a price changed in the app's admin
   shows here without editing the page. If the app is on a **different host** (`naati.edubenchmark.com`), the app's
   `.env` needs:
   ```
   CORS_ORIGINS=https://edubenchmark.com
   ```
   That allows reading public plan data only; nothing behind a login is shared. If the app can't be reached, the page
   still works and shows the text already in it ("See price at sign-up" / "Contact us").
3. **Menus.** Add a **NAATI CCL** link to the site's menus and footer so the page can be found.
4. **Social image.** Add `og:image` / `twitter:image` in the head, as on `/course/oet`.
5. If the page template is a copy of `/course/oet`, remove the OET content and the OET-only scripts (price tabs,
   Razorpay) but it's fine to leave its accordion and sticky-bar scripts: `naaticourse.js` takes over those parts.

## Please confirm before going live

- **Text**: the wording comes from the NAATI app's own content. Please check it, especially the disclaimer under the
  FAQ (that Benchmark is not associated with NAATI and that scores are estimates).
- **Languages**: the page says practice starts with Filipino (Tagalog) and more languages are being added. Update
  the "English & Your Community Language" row and the FAQ answer when more go live.
- **Testimonials**: left out on purpose until there are real NAATI student reviews. A comment in the content shows
  where to add them, using the same markup as the OET page.
- **Coaching**: shown as "Contact us", linking to `/contact-us`. If it gets an online price in the app, the button
  switches to Sign Up automatically.

## How it behaves

- Free → `{app}/signup`. Self-Study → `{app}/enrol/self-study`, which sends a signed-out visitor to sign up first and
  then straight to Stripe checkout. A plan the app marks as contact-only shows "Contact us" instead.
- The sticky header and green bar keep their height reserved while fixed, so the page doesn't jump when they stick.
- The FAQ is also in the head as `FAQPage` structured data for search engines. If you change a question in the
  content, change it in `naati-head.php` too.

## Previewing without PHP (for us, not needed on the server)

`python -I edubenchmark-site/preview.py edubenchmark-site 8091`, then open http://localhost:8091/course/naati. It takes
the live `/course/oet` page as the shell (header, footer, stylesheets), swaps in this content and head, forwards
`/api/*` to the local NAATI API on port 8000, and drops the tracking scripts.
