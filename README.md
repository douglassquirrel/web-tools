# web-tools

Small command-line tools for fetching web pages and reading their text, for anyone who keeps the
sources they cite or reads what a page says from a script. `fetch-page` fetches one page and says
plainly what came back: the page, a refusal (a bot check or a sign-in page, even one that arrives
looking like a page), a missing page, or no answer, and can save the page exactly as it came.
`page-text` reads a saved HTML file and gives its readable text: the article where the page marks
one, without menus, adverts and footers, in plain text for people or as typed blocks in JSON for
programs. `save-page` does both at once, for one page or a list of them: it keeps each page as a
source, with its text in a file beside it, and saves nothing for a page it cannot get.

## Requirements

- macOS with the Python 3 that comes with it (`/usr/bin/python3`, 3.9 or later). Nothing else:
  both commands use Python's standard library only.

## Installation

```sh
git clone https://github.com/douglassquirrel/web-tools.git
cd web-tools
./fetch-page --help
```

Run the commands from where you cloned them (or by their full path, from any folder). Nothing is
installed and nothing is copied.

## Quick start

```console
$ ./fetch-page https://news.example.org/story --save story.html --dry-run
would fetch: https://news.example.org/story
would send User-Agent: Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Safari/605.1.15
would save to: story.html
```

## Usage

### fetch-page

```
fetch-page URL [--save FILE] [--json] [--timeout SECONDS] [--named | --user-agent TEXT]
           [--if-none-match TEXT] [--if-modified-since TIME] [--max-bytes N] [--dry-run]
```

Fetches one `http` or `https` address and reports what came back. It follows redirects itself (at
most 5), sends a plain browser-like request with no cookies, keeps nothing between runs, and sends
nothing anywhere but the request for the page and its redirects: no archive service, no lookup, no
telemetry.

**Who it says it is.** To most sites it names itself as a browser does, since some refuse anything
else. Wikimedia's sites (Wikipedia, Wiktionary, Wikidata and their sisters) are the exception. Their
policy asks automated tools to say who they are and how to reach the maker, and they limit
anonymous ones. To those it sends `web-tools-fetch-page/1 (https://github.com/douglassquirrel/web-tools)`.
The choice is made for each request, redirects included, and `--dry-run` says which it would send.
With `--named` it sends that name to any site: for a service meant for programs, where saying so is
the honest thing. The name gives the address of this repository. `--user-agent TEXT` sends a name of
your own instead, exactly as given, to every site.

**Only if it has changed.** Keep the `etag` and `last_modified` a fetch reports, and give them back the
next time with `--if-none-match` and `--if-modified-since` (either, or both). A site that supports it
answers that the page has not changed, without sending it again: the verdict is then `not changed`,
the exit code 10, and nothing is saved. A site that does not sends the page as ever. Keep the two only
from a fetch whose page you kept: they are reported for a page cut short or not saved as well, and
giving those back can get you `not changed` for a page you do not have. An answer may leave either
one out, so do not replace one you have with an empty one.

| Flag | What it does |
|---|---|
| `--save FILE` | Writes the body, exactly as fetched, to `FILE`, which must not exist yet. Only an `ok` page that was not cut short is saved. |
| `--json` | One JSON object instead of plain lines. |
| `--timeout SECONDS` | How long to wait for a silent site (default 30, at most 86400, a day). |
| `--named` | Tells any site that the request comes from this program, not a browser (above). |
| `--user-agent TEXT` | Sends exactly `TEXT` as the User-Agent, to every site. Plain ASCII, not empty, with no line break or other control character; not with `--named`. |
| `--if-none-match TEXT` | Asks for the page only if its `etag` is no longer `TEXT`. Give it as reported, its quotes included: `'"abc"'` in a shell. |
| `--if-modified-since TIME` | Asks for the page only if it has changed since `TIME`, in the form of `last_modified`: `2026-12-25T14:05:09Z`. |
| `--max-bytes N` | Reads at most `N` bytes, whatever the kind, in place of the limits below. |
| `--dry-run` | Says what it would fetch, the User-Agent it would send (and the `etag` or time, if given), and where it would save; makes no request. |

Flags are written in full: a shortened one is refused (exit 2).

It reads at most 2 MB of a page and 50 MB of a PDF (told by its content type, or by a body
beginning `%PDF`). A longer body is cut short, reported as `truncated`, and never saved.

**The verdict** is one of:

| Verdict | When |
|---|---|
| `ok` | The page came back whole (200, or 203), as far as can be known, and it is not a refusal. What there is to doubt is said in `detail`. |
| `not changed` | 304, when `--if-none-match` or `--if-modified-since` was given. |
| `broken` | 404 or 410. |
| `refused` | 401 or 403, or a refusal told by one of the tests below; `refused_by` names the test. |
| `later` | 429, or 503 with no sign of a bot check: the site may answer if asked later. A `Retry-After` it sends is given in `detail` ("the site asks to wait 120 seconds"). |
| `unreachable` | No answer at all: a name that does not resolve, a refused connection, a timeout. |
| `could not tell` | Anything else: another status (a 202 or 206 too), a page that is not whole or not as it was asked for (below), more than 5 redirects, or a redirect that is not followed; `detail` says what. |

**Not the whole page.** These are `could not tell`, and nothing is saved: an answer that breaks off before
its end ("the connection ended after 30000 of 80000 bytes"); one the site sent packed (gzip, say), though
it was asked not to; a 200 with nothing in it; one where the site stops sending half way. A 404, or any
other verdict told by the status, stands all the same.

**This machine and private networks.** Neither a name on the web that leads to one nor a redirect from the
web gets anything sent there: the address really reached is looked at first (`could not tell`). This
machine's own public address counts too, and in IPv6 its neighbours'. An address that is plainly local as
you give it is fetched, and may redirect within the network: a number (`http://192.168.1.7/`); a name
without a dot, of plain letters, digits and hyphens (`localhost`, but not `3nas` or `my_nas`); or one that
ends in `.localhost`, `.local`, `.lan`, `.internal`, `.home.arpa` or `.test`. For a server of your own with
a full name, give its number.

**Redirects** to anything but http or https, or to a malformed address, are not followed.

**A doubt about an `ok` page,** in `detail`: a redirect led from https to http, where anybody on the way
can change the page; or the site did not say how long the page is, so a connection that broke cannot
be told from the page's end.

A refusal can arrive as a 200. These tests catch the common ones, in this order:

| `refused_by` | The test |
|---|---|
| `status` | 401 or 403. |
| `title` | The title contains "just a moment", "access denied", "attention required", "are you a robot", "verify you are human", "verify you are a human", "security check", "verification required", "complete this challenge", "checking your browser" or "one more step" (any case). |
| `sign-in address` | The final address's path has a part `login`, `signin`, `sign-in` or `sign_in`, or its host begins `accounts.`, `login.`, `signin.`, `auth.` or `sso.`. |
| `challenge header` | The answer has the header `cf-mitigated: challenge` (Cloudflare), or `x-amzn-waf-action` with `challenge` or `captcha` (Amazon). |
| `challenge markup` | An HTML page under 50 KB contains `challenge-platform`, `cf-chl-`, `g-recaptcha`, `h-captcha`, `cf-turnstile`, `friendlycaptcha` or `frc-captcha`. A `challenge-platform` whose path leads to `scripts/jsd/` (directly, or after `h/` and one more part) is not counted: Cloudflare puts that script on pages it lets through. |
| `password form` | An HTML page under 50 KB has a password field and no `<article>`. |
| `captcha` | An HTML page under 50 KB with no `<article>` mentions "captcha" anywhere in its markup: a captcha service not named above. |

Of a page cut short, by the limit or by a broken connection, the last two tests are not tried, since an `<article>` may lie past the cut, and
`challenge markup` is tried only if the site gave a size under 50 KB: read `truncated` with the verdict.

**The report**, in plain `name: value` lines (a missing value left empty, `yes`/`no` for true and
false), or with `--json` as one object with the same names (a missing value `null`):

| Name | What it is |
|---|---|
| `verdict`, `refused_by` | As above. |
| `url`, `final_url` | The address asked for, and the one the redirects ended at. |
| `status`, `content_type` | The HTTP status and content type of the last answer. |
| `kind` | `html`, `pdf` or `other`. |
| `title` | The page's title, for HTML (`<title>`, else `og:title`, else the first `h1`). |
| `size`, `truncated` | How many bytes were read (of a page that broke off or stalled, perhaps fewer than came), and whether the cap cut it short. |
| `fetched_at` | When, in UTC. |
| `last_modified` | When the page, or picture, was last changed, in UTC, by the last answer's `Last-Modified` header. Missing where the server sends none, or one that cannot be read or has no time zone. It is only the server's word, and it changes no verdict. |
| `etag` | The site's own mark for this version of the page (its `ETag` header), as given, quotes included. To give one back, take it from `--json`, which changes nothing in it. |
| `saved` | The file written, if any. |
| `detail` | What went wrong, in words, where something did; for an `ok` page, what there is to doubt. |

Against an invented page served on this machine:

```console
$ fetch-page http://127.0.0.1:8765/story.html --save story.html
verdict: ok
refused_by: 
url: http://127.0.0.1:8765/story.html
final_url: http://127.0.0.1:8765/story.html
status: 200
content_type: text/html
kind: html
title: Harbour reopens | Example Gazette
size: 552
truncated: no
fetched_at: 2026-12-25T17:12:59Z
last_modified: 2026-12-25T17:12:58Z
etag: 
saved: story.html
detail: 

$ fetch-page http://127.0.0.1:8765/story.html --json
{"verdict": "ok", "refused_by": null, "url": "http://127.0.0.1:8765/story.html", "final_url": "http://127.0.0.1:8765/story.html", "status": 200, "content_type": "text/html", "kind": "html", "title": "Harbour reopens | Example Gazette", "size": 552, "truncated": false, "fetched_at": "2026-12-25T17:12:59Z", "last_modified": "2026-12-25T17:12:58Z", "etag": null, "saved": null, "detail": null}

$ fetch-page http://127.0.0.1:8765/gone.html
fetch-page: the page is not there (HTTP 404). Check the address.
verdict: broken
...
```

**Control characters** that a site or a page sends (an ESC could clear your terminal, or write over a line)
are `�` in the plain report and in the header lines of `page-text` and `save-page`, and so are the marks that
turn the direction of writing. `--json` writes them as `\u001b`, so a header's value (`etag`, say) loses
nothing. In what a page says, its title and text, control characters are `�` in both forms, with the two
marks that turn letters round whatever they are; the other marks of direction, ordinary in Hebrew and
Arabic, are kept in the text.

The report goes to standard output and any message to standard error, so a program can read the
report and the exit code alone.

### page-text

```
page-text FILE [--json] [--whole] [--url URL] [--charset NAME]
```

Reads one HTML file on disk and prints its readable text. It makes no request and writes nothing;
redirect the output where you want it.

| Flag | What it does |
|---|---|
| `--json` | One JSON object: the header fields and `blocks`. |
| `--whole` | The whole page, even when it marks an article. |
| `--url URL` | The page's address for the header and for resolving links in JSON (else its `<link rel="canonical">`, else `og:url`). |
| `--charset NAME` | Read the file in this character set, overriding any byte-order mark or `<meta>` tag. |

- **The page's own article** is found by its headline, the first `h1` that is reading matter. The
  innermost `<article>`, `<main>` or `role="main"` element holding it is taken. With no headline:
  the first `<main>` (or `role="main"`), else the `<article>` with the most words. With none, it
  gives the whole page. The header's `scope` says which: `article`, `main` or `whole page`. So a
  page whose related-story cards are `<article>` elements still gives its story. It does not guess
  where an unmarked article is.
- **Left out:** scripts, styles, menus (`nav`), `aside`, buttons, menus to choose from and boxes to write in
  (`button`, `select`, `textarea`), frames, `svg`, anything `hidden` or `aria-hidden`, and the site's
  `header` and `footer` (but a `header` or `footer` inside the article is kept, for its headline or byline).
- **What is left out is counted,** so that you know when to look: `left_out` says how many words of the page
  are not in the text, and where they stood: "3000 words outside the article, 240 in menus". With
  `--json` it is an object of numbers: `outside`, `menus`, `asides`, `header_and_footer`, `controls` and
  `hidden` (what stands in a `noscript` too). Scripts, styles, drawings, frames, formulas and the words inside
  an `object` or a `canvas` are not counted.
- **Raised and lowered figures** never run into what stands beside them: `10<sup>6</sup>` gives `10^6`,
  `CO<sub>2</sub>` gives `CO_2`, `<sup>1</sup>/<sub>2</sub>` gives `1/2`, and a footnote's mark that is a link
  gives `[4]`. Where the figure could be misread it is in brackets: `2^(n+1)`, `2^(1/2)`, and `log_(2)8` where
  another figure follows directly. Raised letters that end a word or a whole number stay as they are: `19th`,
  `1er`, `XIXe`, `no`, `BrandTM`.
- **What cannot be told apart** in them: a footnote's mark that is no link is given as a power (`2019^4`), and so
  are the end of a word in one letter (`S^t`) and raised cents (`$4^99`); a power of several letters is not
  marked (`2nk`), nor is a single `a`, `e` or `o` after a whole number (`2a`); two raised figures side by side
  (`10^1^2`) may be one figure, or a power and a note. Look at the page itself before you cite such a figure.
- **A formula** (`math`) leaves `[formula]` where it stood.
- **The text in a form** is given, but does not decide which part of the page is taken, nor the title, unless
  most of the page is in one.
- **A link in a link,** which no page should have, is given as two.
- **Kept,** in the page's order: headings with their level, paragraphs, list items and block
  quotes. Text loose in a `div` becomes a paragraph of its own.
- **The character set** normally comes from a byte-order mark, else the page's `<meta>` tag, else UTF-8.
  If only the site gave the character set, supply it yourself. For example, use
  `page-text story.html --charset UTF-16LE` for little-endian UTF-16 without a byte-order mark,
  or `UTF-16BE` for big-endian. As with a page's own label, Latin-1 and ASCII mean Windows-1252.
  Bytes that cannot be read become `�`. A wrong character set can give garbled text.

The plain output is a header (`url`, `title`, `author`, `scope`, `left_out`), a blank line, then each block as
a paragraph: a heading as `#` marks to its level, a list item as `- `, a quote as `> `, a link as
its text. In `--json`, each block has `kind` (`heading`, `paragraph`, `list item`, `quote`),
`level` (headings only), `text`, `links` (each `text`, `href` and `absolute_url`), `in_article`, `in_form` and `styles`.
A missing `url`, `title` or `author` is `null`. `styles` lists the block's bold runs (text in
`<strong>` or `<b>`), each `{"style": "bold", "text": ..., "start": N}`, where `start` is where the
run begins in `text`. So `<p><strong>Robin</strong>: Welcome back.</p>` gives
`[{"style": "bold", "text": "Robin", "start": 0}]`. Two bold runs with only a plain space between
them are listed as two. Only bold for now.

Each link keeps its `href` as written. With a page address of `https://gazette.example.org/news/story`,
an `href` of `../map#pier` gives an `absolute_url` of `https://gazette.example.org/map#pier`.
If the page has a `<base href>`, `page-text` resolves the first such `href` against the header's
`url`, then each link against the result. The header's `url` stays the same. A missing or empty
base uses the page address. If the page address or the resolved base lacks a scheme or host,
or cannot be determined, every `absolute_url` is `null`, even for a link already written in full.
An empty link `href` or a link that cannot be resolved also gives `null`. Links are never followed.
An address can use another scheme such as `mailto:` and is no guarantee that the link works or
is safe to open.

```console
$ page-text story.html
url: https://gazette.example.org/harbour
title: Harbour reopens | Example Gazette
author: Sam Reporter
scope: article
left_out: 1 word in menus, 3 in the site's header and footer

# Harbour reopens

The harbour reopened on Monday, the council said.

## What changes

- Ferries run hourly

- Parking is free until March

$ page-text story.html --json
{"url": "https://gazette.example.org/harbour", "title": "Harbour reopens | Example Gazette", "author": "Sam Reporter", "scope": "article", "left_out": {"outside": 0, "menus": 1, "asides": 0, "header_and_footer": 3, "controls": 0, "hidden": 0}, "blocks": [{"kind": "heading", "level": 1, "text": "Harbour reopens", "links": [], "in_article": true, "in_form": false, "styles": []}, {"kind": "paragraph", "text": "The harbour reopened on Monday, the council said.", "links": [{"text": "the council said", "href": "https://council.example.org/notice", "absolute_url": "https://council.example.org/notice"}], "in_article": true, "in_form": false, "styles": []}, {"kind": "heading", "level": 2, "text": "What changes", "links": [], "in_article": true, "in_form": false, "styles": []}, {"kind": "list item", "text": "Ferries run hourly", "links": [], "in_article": true, "in_form": false, "styles": []}, {"kind": "list item", "text": "Parking is free until March", "links": [], "in_article": true, "in_form": false, "styles": []}]}
```

### save-page

```
save-page URL --name NAME --into DIR --text-into DIR [--timeout SECONDS] [--dry-run] [--json]
save-page --from FILE --into DIR --text-into DIR [--timeout SECONDS] [--dry-run] [--json]
```

Keeps a web page as a source, with its text beside it, by doing what `fetch-page --save` and
`page-text` do, in one step. The folders and names come only from the command line.

| What came back | What it writes |
|---|---|
| An `ok` HTML page | `DIR/NAME.html`, exactly as fetched, and `TEXTDIR/NAME.html.txt`: a header (`url`, `final_url`, `fetched_at`, `title`, `status`, `scope`, `author`, `words`, `detail`, `left_out`), a blank line, then the text as `page-text` gives it |
| An `ok` PDF | `DIR/NAME.pdf`, and no text file (it says so): make its text with a PDF tool |
| An `ok` answer that is neither (an image, plain text), also where the site calls it a web page | Nothing |
| Anything but `ok`, or over the cap | Nothing, in either folder; one line says what came back, so the page can be saved from a browser |

- **It never writes over a file.** Any `NAME.*` in either folder blocks `NAME` (`notes.pdf` blocks
  a new `notes.html`). On a disk that treats capitals alike, `Story.html` also blocks `story`.
  `NAME` is a plain file name: no `/`, not starting with `.`.
- **Nothing is left half-done.** On a disk with hard links, a file gets its name only when it is
  whole. If the text file cannot be written, the `.html` is removed again. A stop (Ctrl-C, or a
  `kill`) while the two are written takes effect when both are there. Only a `kill -9`, or the
  machine going down, can leave a hidden `.web-tools-part-...` file, which may be deleted, or
  in a rare moment a page without its text.
  On a disk without hard links (exFAT, for example), either can also leave an empty file under
  the page's own name. If it does, remove it by hand before using that name again.
- **A doubt is said.** What `fetch-page` gives in `detail` for an `ok` page (a redirect from https to http, a
  page whose end is not known) is added to the line that says what was saved, and stands as `detail` in the
  text file's header, which is empty otherwise. With `--from` the tally counts such pages ("1 in doubt").
- **Another page than the one asked for.** A site may send the address of a page that is gone to its front
  page. When the page came from another address, the line says so ("sent on to ADDRESS: check that it is
  the page"), and the tally counts it ("1 sent on"). A change from http to https, of `www.` or of a last
  `/` is not counted. The page is saved, and the exit code stays, since most such moves are honest.
- **What was left out is said** on the line and in the text file's header, in words, as `page-text` counts it.
- **Mostly a form.** A page with most of its words in a form, and fewer than 100 outside, may be a sign-in or consent page that no
  test caught. It is saved, and exits 10; its line, the warning and `detail` say how many of its words stand in
  a form, and the tally counts it. A page that its site builds as one form is told of in the same way.
- **Short text.** A page with fewer than 100 words of text outside its forms is saved, with a warning and exit 10. It
  may build its text with JavaScript, which these tools do not run. Check it, and save it from a
  browser if the text is missing.
- **Perhaps misread.** Sometimes the part taken has fewer than 100 words but the whole page has at
  least 100, and three times as many. Then the page is saved, the warning gives both counts, and
  it exits 11, so a page the tool may have misread is told apart from a JavaScript page.
  `page-text --whole` gives the whole page.
- **`--from FILE`** saves many pages in one run. The file has one `URL NAME` pair to a line, with
  blank lines and `#` comments skipped. The run goes on past a page it cannot get or a line that is
  not a pair, says what became of each, and ends with a tally. It waits 1 second before a page
  from the same site as the page just fetched, to be polite.
- **`--dry-run`** says what it would fetch and write, and what it would refuse, and fetches nothing.

With `sources/text/` already made, preview the file names without fetching the page:

```console
$ ./save-page https://news.example.org/story --name harbour --into sources --text-into sources/text --dry-run
would fetch: https://news.example.org/story
would write: sources/harbour.html and sources/text/harbour.html.txt (or sources/harbour.pdf, if it is a PDF)
```

**`--json`** prints one object on one line of standard output for each page, even when it could
not be saved. With `--from`, each entry gets a line in input order, including bad lines. Blank
lines and comments are skipped and there is no tally. The files and exit codes stay the same.
A command-line usage error gives no object.

Each object has the ten text header fields above, `verdict` and `warning`. Missing values are `null`.
`status` and `words` are numbers. As in `page-text --json`, `left_out` gives word counts by place.
For a PDF or an unsaved page, `scope`, `author`, `words` and `left_out` are `null`.

`warning` is `short text` or `mostly in a form` for a page that would exit 10 on its own,
`perhaps misread` for one that would exit 11, and `null` otherwise. The full message still
goes to standard error, even with `--from`.

- `ok` means saved, including a page with a warning or a PDF. For a PDF, `detail` says
  that there is no text file.
- `refused`, `broken`, `unreachable`, `could not tell`, `later`, `over the cap`, `write failed`
  and `failed` are the reasons a page was not saved, as in the plain tally. Read `detail` for more.
- `bad line` and `name taken` mark list entries that could not be fetched. A dry run gives
  `would fetch` for each valid entry, with the planned files in `detail`.

Against the same invented page, in a folder with `sources/text/` made:

```console
$ save-page http://127.0.0.1:8765/story.html --name harbour-1 --into sources --text-into sources/text
save-page: harbour-1 has only 20 words of text: the page may build its text with JavaScript. Check it, and save it from a browser if the text is missing.
saved sources/harbour-1.html and sources/text/harbour-1.html.txt (article, 20 words); left out: 1 word in menus, 3 in the site's header and footer

$ cat sources/text/harbour-1.html.txt
url: http://127.0.0.1:8765/story.html
final_url: http://127.0.0.1:8765/story.html
fetched_at: 2026-11-28T10:50:15Z
title: Harbour reopens | Example Gazette
status: 200
scope: article
author: Sam Reporter
words: 20
detail: 
left_out: 1 word in menus, 3 in the site's header and footer

# Harbour reopens

The harbour reopened on Monday, the council said.

## What changes

- Ferries run hourly

- Parking is free until March

$ cat list.txt
# sources for chapter 3
http://127.0.0.1:8765/story.html harbour
http://127.0.0.1:8765/gone.html missing

$ save-page --from list.txt --into sources --text-into sources/text
saved sources/harbour.html and sources/text/harbour.html.txt (article, 20 words); left out: 1 word in menus, 3 in the site's header and footer; short text: check it in a browser
not saved missing: broken (HTTP 404). Nothing was saved; save it from a browser if it is needed.
saved 1 of 2 (1 with short text); not saved 1: broken 1
```

(The first exits 10, for the short text; the list exits 1, since one page was not saved.)

## Errors and exit codes

Every failure is one plain line on standard error starting with the command's name, and an exit
code of its own. No command should ever print a Python traceback; one that does has a fault.

Any command ends quietly with exit 141 when its output is closed early (`page-text page.html | head -1`).
Where the terminal cannot show a character, plain output has `?` in its place, and `--json` escapes it,
so that nothing is lost. A fault in reading or writing that no other code covers (a full disk, say) is exit 74.

### fetch-page

| Exit | Meaning | What to do |
|---|---|---|
| 0 | ok (and saved, if `--save` was given) | |
| 2 | Usage error, nothing fetched: not one http(s) address, a `--save` file that exists or whose folder does not, a timeout or a `--max-bytes` that is not a number above 0, a timeout of more than a day, a shortened flag, text or a time that cannot be sent | Correct the command. |
| 3 | refused | Open the page in a browser if you need it. |
| 4 | broken | Check the address. |
| 5 | unreachable | Check the address and the connection. |
| 6 | could not tell | Read `detail`; the status says more. |
| 7 | later | Try again later. |
| 8 | ok, but over the cap, so nothing was saved | The page is larger than 2 MB (50 MB for a PDF), or than `--max-bytes`: give a larger one if you want it. |
| 9 | ok, but saving failed (no room, no permission, or the file appeared while fetching) | Read the message; nothing was left half-written. |
| 10 | not changed since the `etag` or time given; nothing saved | Nothing: use the copy you have. |
| 130 | Stopped with Ctrl-C; nothing saved, unless it says that the file was | |

### page-text

| Exit | Meaning | What to do |
|---|---|---|
| 0 | The text was given | |
| 2 | Usage error, including an unknown character set or one unsuitable for HTML | Correct the command. |
| 3 | The file is not there, is a folder, or cannot be read | Check the name and its permissions. |
| 4 | The file is not HTML: it says what it seems to be (a PDF, an image, a zip file, packed with gzip, binary data, plain text, empty) | Give it an HTML file. |
| 130 | Stopped with Ctrl-C | |

### save-page

For one page:

| Exit | Meaning | What to do |
|---|---|---|
| 0 | Saved | |
| 2 | Usage error, nothing fetched: a `NAME.*` that exists in either folder (named), a name that is not a plain file name, a folder that does not exist or cannot be read, not one http(s) address | Choose another name, or correct the command. |
| 3, 4, 5, 6, 7, 8 | Not saved: refused, broken, unreachable, could not tell (or neither a page nor a PDF), later, over the cap, as for `fetch-page` | Save the page from a browser if it is needed. |
| 9 | Could not write; nothing was left | Read the message (no room, no permission). |
| 10 | Saved, but under 100 words of text outside forms | Check it: is it the page, or a sign-in or consent page? Save it from a browser if the text is missing. |
| 11 | Saved, but perhaps misread: the part taken is short and the whole page is not | Check it; `page-text --whole` gives the whole page. |
| 130 | Stopped with Ctrl-C; it says so if a page was being saved, which is then whole | |

With `--from`: 0 when every page was saved, 1 when any page was not or a line was not a
`URL NAME` pair (the tally says which), 2 for a usage error. No one page ends the list: one that fails in
a way `save-page` does not know is `failed` in the tally, with the reason on its line.

## Testing

```sh
.venv/bin/pytest          # the whole suite, with coverage
.venv/bin/ruff check .    # lint
```

The suite (987 tests, about 20 seconds) needs no network: every fetch is from a test server on
127.0.0.1 (`tests/site.py`), and a guard in `tests/conftest.py` fails any test that looks up a name
or opens a connection anywhere else. Coverage is 100% of lines and branches. `tests/tier1/` holds
the pure functions (the verdict, the address check, the character set, the blocks, the article);
`tests/tier2/` runs each command, most tests in process and a few as the program itself under
`/usr/bin/python3`. There are no slow tests.

**Manual check (Tier 3).** Read-only, against `example.com` only, which is reserved for
documentation, so it leaves no trail of what anyone reads:

From an empty scratch folder, with `WT` set to the folder you cloned into:

```sh
"$WT/fetch-page" https://example.com/
"$WT/fetch-page" https://example.com/ --save example.html
"$WT/page-text" example.html --url https://example.com/
mkdir text && "$WT/save-page" https://example.com/ --name example-kept --into . --text-into text
"$WT/fetch-page" https://en.wikipedia.org/wiki/Example --dry-run
"$WT/fetch-page" https://en.wikipedia.org/wiki/Example
```

Expect `verdict: ok`, `title: Example Domain`, exit 0 for the first three, and a saved file the
size `fetch-page` reported. The fourth saves `example-kept.html` and `text/example-kept.html.txt` and
exits 10, since example.com has only about 25 words. The last two check the named User-Agent: the
dry run shows `web-tools-fetch-page/1 (...)`, and the fetch gives `verdict: ok`, `status: 200`,
`title: Example - Wikipedia`. Done on 28 November 2026 under the Mac's own Python 3.9.6: all as
expected, https certificates checked. Wikipedia had given the browser-like agent 429. On 25 December
2026 the first command was run again, with and without `--named`: both `ok`, with a `last_modified`.
Given that time back with `--if-modified-since`, or the `etag` that came with the answer with
`--if-none-match`, the site gave `not changed`, exit 10; `--max-bytes 100` with `--save` gave exit 8.

## Known limitations and non-goals

- It does not guess where an article is when the page does not mark it: it gives the whole page and
  says so. A guessing library would be a third-party package, and these tools have none.
- It does not run JavaScript. A page that builds its text in the browser gives little or nothing.
- The refusal tests catch common bot checks and sign-in pages, not all. A refusal they miss is
  reported `ok`; read the title.
- It does not log in, keep cookies, retry, or use an archive service, on purpose.
- A page on the web can still redirect to your router's public address.
- Where the web itself is reached through private addresses (some VPNs and proxies), its pages are not
  fetched, since they cannot be told from local ones. Nor is a server on your own network by https, if its
  certificate is only for a full name.
- A UTF-16 page that only its site says is UTF-16 still looks like binary data to `page-text`
  unless you give its character set with `--charset`.
- A large page made to be slow can still take minutes to read: thousands of quotes never closed, say.

## Notes for users

- 28 November 2026: `fetch-page` and `page-text` first released.
- 28 November 2026: `save-page` added, for one page or a list (`--from`).
- 28 November 2026: `page-text` now takes the page's own article, found by its headline, not the
  first `<article>`; `scope` can now also be `main`. On a page whose related-story cards are
  `<article>` elements, it gives the story, where it used to give a card.
- 28 November 2026: `save-page` exits 11 for a page perhaps misread (the part taken short, the whole
  page not), apart from 10 for a page short throughout.
- 28 November 2026: `page-text --json` gives each block a `styles` list: its bold runs and where each
  starts. The plain output is unchanged.
- 28 November 2026: `fetch-page` catches more bot checks (more title phrases, Friendly Captcha,
  and a general `captcha` test); a page it used to call `ok` may now be `refused`.
- 28 November 2026: `fetch-page` names itself to Wikimedia's sites (`web-tools-fetch-page/1 (...)`)
  and reports `Retry-After`; `--dry-run` shows the User-Agent; `save-page --from` waits 1 second
  between pages from the same site.
- 28 November 2026: `fetch-page` no longer takes Cloudflare's passive script (`challenge-platform/.../scripts/jsd/`)
  alone for a bot check; a page it used to call `refused` (`challenge markup`) may now be `ok`, and `save-page` saves it.
- 25 December 2026: `fetch-page` reports `last_modified`, after `fetched_at`: one more line in the plain
  report and one more name in the JSON. `--named` tells any site that the request comes from a program.
  A shortened flag (`--time` for `--timeout`), which used to be accepted, is now refused with exit 2.
- 25 December 2026: `fetch-page` takes a name of your own (`--user-agent`), a limit of your own
  (`--max-bytes`), and an earlier `etag` or `last_modified` (`--if-none-match`, `--if-modified-since`):
  a page that has not changed is the new verdict `not changed`, exit 10. The report has one more line and
  name, `etag`, after `last_modified`. `page-text` and `save-page` now refuse a shortened flag too.
- 25 December 2026: mended: since `last_modified` was added earlier the same day, a badly written
  `Last-Modified` header could stop `fetch-page` and `save-page` with a Python traceback.
- 25 December 2026: mended: a malformed address (`http://[::1`, `http://a..b/`), a redirect to one, and a
  huge `--timeout` stopped `fetch-page` and `save-page` with a Python traceback. The address and the
  timeout are now usage errors, exit 2, and the redirect is `could not tell`, exit 6. `--timeout` takes
  at most a day (86400). Of a page cut short, the tests for small pages are tried only where they can be
  trusted.
- 25 December 2026: mended: odd pages that stopped every command with a Python traceback are now read: a
  malformed `<![ ...>` section is passed over, a character set that is not one for pages (`charset=hex`)
  counts as unknown, and what cannot be read becomes U+FFFD. `save-page` left such a page without its
  text file once; it no longer does. `save-page --from` goes on past any page that fails. An address
  or a name that is not UTF-8, a name with a null character and a folder that cannot be read are usage
  errors, or bad lines in a list. An IPv6
  address no longer needs its port written out.
- 25 December 2026: mended: under the Mac's Python, `<![endif]-->` outside a comment, an old way to hide
  markup from Internet Explorer, made `page-text` and `save-page` lose the text after it, sometimes the
  whole page, without a word. Read again any page whose text looked short. `fetch-page` gives
  `last_modified` again for a year of two digits (`06 Nov 94`), lost earlier the same day.
- 25 December 2026: mended: output closed early, or to a terminal that cannot show it, no longer gives a
  Python traceback (exit 141, and `?` or an escape). Ctrl-C while a file is being written takes effect
  once it is whole, and for `save-page` once the text is written too. A title outside a `<head>` tag is no
  longer given as text as well. A fault in reading or writing that no other code covers is exit 74. Large
  pages of tags or comments never closed are read in seconds, not minutes.
- 25 December 2026: only a whole page is `ok`. An answer that ends before the length the site gave, that comes
  packed, or that has nothing in it, and a success other than 200 and 203 (a 202, say), was `ok`, exit 0,
  and saved; it is now `could not tell`, exit 6, and is not. A page saved before may be cut short: compare
  its end with the site's. `save-page` no longer keeps an image, or anything else that is no page, which
  the site calls one. A doubt about an `ok` page is now in `detail`, which used to be empty for one, and
  on `save-page`'s line.
- 25 December 2026: safety: a page out on the web can no longer redirect `fetch-page` or `save-page` to a
  service on your own machine or a private network. A name on the web that leads there is refused as well
  (`could not tell`, exit 6): for a server of your own with a full name, give its number instead.
- 25 December 2026: a file being saved has its name only when it is whole, and a `kill` waits until it is, as
  Ctrl-C did already: a stop could leave half a page under a source's name, which then counted as saved.
- 25 December 2026: `page-text` reads a UTF-16 page with a byte-order mark, which it took for binary data.
- 25 December 2026: `save-page` says when a page came from another address than the one asked for, on its line
  and in the tally. The text file's header has one more line, `detail`, after `words`: what there is to doubt
  about the page, or nothing; the tally counts pages in doubt.
- 25 December 2026: control characters from a page or a site no longer reach your terminal or a text file
  (`�`, or an escape in `--json`).
- 25 December 2026: a page that stops coming half way is `could not tell`, exit 6, no longer `unreachable`,
  exit 5, and a 404 that does so stays `broken`.
- 25 December 2026: mended: a redirect to an address written in raw UTF-8 (`/café`) went to a wrong one. A web
  page that its site calls a PDF is read and saved as a page. Ctrl-C at the moment a file could not be
  written stops a list, and no longer says that the file was saved.
- 26 December 2026: the text of some pages changes. A raised or lowered figure no longer runs into what stands
  before it (`10^6`, which was `106`; `CO_2`; `[4]` for a footnote's link), a formula leaves `[formula]`, and
  the text in a form is kept: a page all in one form came out empty. Word counts change a little on such
  pages. Text files made before are as they were.
- 26 December 2026: `page-text` and `save-page` say how many words they left out, and where they stood: a new
  header line, `left_out`, after the others; the same name in `--json`; and words on `save-page`'s line.
- 26 December 2026: mended: a figure straight after a raised or lowered one no longer runs into it
  (`log_(2)8`), and one with a sign or a stroke inside is in brackets (`2^(n+1)`). A page that is mostly a form
  (a sign-in or consent page) of 100 words or more is told of again, with exit 10: since earlier the same day it was
  saved with exit 0. A `head`, `svg` or `math` never closed no longer takes the text after it along.
  `page-text --json` says of each block whether it stands in a form (`in_form`).
- 26 December 2026: mended: on a page that leaves out `</head>`, the words before its first block were lost
  without a sign, and so were words standing loose inside a head. A head now ends where a browser ends it.
  Read again a page whose text seemed to start late.
- 26 December 2026: the text and the counts of some pages change. A number partly in bold keeps its whole
  figure (`10^6/_10`, `12.5^a`); a fraction's stroke may stand in a tag of its own; `10 1⁄2` with a fraction
  slash is a mixed number; an exponent with a lowered sign is in brackets (`e^(x_1)`). A form decides the
  title and the part taken only where it alone holds most of the words. `left_out` counts a word cut by
  bold or italic once, and formulas outside the article not at all.
- 26 December 2026: mended: on a page whose every word stands in a form, the title and the part taken are
  chosen from all of it again (the form with most of the words alone had been let decide).
- 26 December 2026: mended: a text box that holds `<script>` or `<style>` ended the page under the Mac's
  Python, and a text box never closed took everything after it under a newer one.
- 26 December 2026: `save-page` says "sent on" also for a redirect that changes where a path or a query is
  split, and refuses, before it asks the site, a name that this disk takes for one already there (`story`
  beside `Story.html`). "What changes" now says how to free a name left empty on a disk without hard links.
- 31 December 2026: `page-text` takes `--charset NAME`, to read a file in the character set you give (a
  UTF-16 page that only its site named, say). Nothing changes without it.
- 31 December 2026: `page-text --json` gives each link an `absolute_url` beside `href`, which stays as written.
- 31 December 2026: `save-page` takes `--json`: one object for each page, saved or not. Nothing changes
  without it.

## Contributing

Dev tooling (pytest, pytest-cov, ruff) goes in a `.venv/` here: `python3 -m venv .venv &&
.venv/bin/pip install -r requirements-dev.txt`. Every change starts with a failing test.
