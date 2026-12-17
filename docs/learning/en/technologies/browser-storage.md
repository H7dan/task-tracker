# Browser Storage

How the application keeps small interface preferences in the browser. The rule of what may go there, and the full list of keys and cookies, is in [Browser storage](../../../architecture.md#browser-storage).

## Three places in the browser

| Place | Lives until | Sent to the server | Used for |
|---|---|---|---|
| `localStorage` | The user clears it | Never | The theme, the last task list filter of each project |
| `sessionStorage` | The browser tab closes | Never | An unsent transition comment |
| Cookies | Their expiry | With every request | The session, the CSRF secret |

`localStorage` and `sessionStorage` are key-value stores per site: both keys and values are strings. Only JavaScript on the page reads them. Cookies travel to the server with every request, which is why Django uses them for the session.

Any script on the page can read `localStorage`, so it never holds tokens, passwords, or personal data. The session cookie is `HttpOnly`: scripts cannot read it at all.

## The server never trusts it

The user can open the browser's developer tools and change any stored value. So the browser keeps only what changes how a page **looks**. [task-filter.js](../../../../static/js/task-filter.js) turns the stored filter into an ordinary URL parameter, the same one a click on a tab produces. The view checks `?filter=` against a fixed list and falls back to `my` for anything else, so a forged value can at most open the default tab.

## The task filter script

```js
const key = "taskFilter:" + document.currentScript.dataset.project;
```

- One key per project (`taskFilter:5`), because each project's list remembers its own tab.
- `document.currentScript` is the `<script>` element that is running now. The template puts the project ID into its `data-project` attribute, and `dataset.project` reads it. The script needs no global variables.

```js
if (params.has("filter")) { localStorage.setItem(key, params.get("filter")); return; }
const saved = localStorage.getItem(key);
if (saved && saved !== "my") { params.set("filter", saved); location.replace("?" + params); }
```

- A URL **with** `filter` saves it, so clicking a tab is enough to remember it.
- A URL **without** it opens the saved tab. `location.replace()` loads the new URL **instead of** the current one in the history, so the Back button does not return to the unfiltered URL, which would redirect again.
- `my` is the server default, so it needs no second load.

Every storage call is in `try … catch`: some private browsing modes and strict settings block storage and throw an error. The page then still works, it just does not remember the tab.

## The unsent comment script

[transition-comment.js](../../../../static/js/transition-comment.js) protects a comment the user is typing in a status transition form. The template gives the form a key:

```html
<form method="post" data-comment-key="transitionComment:12:rework">
```

- On every `input` event the comment is written to `sessionStorage` under that key.
- When the page loads, a saved comment replaces the default text in the field.
- On `submit` the key is removed: the comment now goes to the server and is stored in the status history.

`sessionStorage` fits here better than `localStorage`. A draft matters only while the user works on it in this tab; a forgotten draft must not appear days later. Each transition has its own key, so a draft typed for Rework never replaces the default text of the Production form. The dialog on the task page and the separate transition page use the same key, so the draft survives either way of sending it.

A tab outlives a sign-out: on a shared computer the next person may sign in in the same tab and find someone else's draft. Every new sign-in passes the sign-in or registration page, so those pages load the same script with a flag:

```html
<script src="/static/js/transition-comment.js" data-forget-all defer></script>
```

The script reads the flag with `"forgetAll" in document.currentScript.dataset` and deletes every key that starts with `transitionComment:`. The Log out button is not a good place for this: its question dialog stops the `submit` event before the user answers, so a listener there would delete the drafts even when the user presses Cancel, and it would miss a session that simply expired.

## One-time messages

`django.contrib.messages` keeps a message such as "Bob has been removed." between a POST and the page after its redirect. Where it waits depends on `MESSAGE_STORAGE`:

- `FallbackStorage`, Django's default, puts it in a `messages` cookie. The cookie is **signed**, so the browser cannot forge a message, but it is not **encrypted**: its value is the message text in base64, which anyone can decode. Member names and the user's email would sit in the browser.
- `SessionStorage` puts it in the session, on the server. The browser keeps only the `sessionid` cookie. A visitor who is not signed in gets a session when a message waits for them.

The project uses `SessionStorage` ([config/settings.py](../../../../config/settings.py)). [config/tests.py](../../../../config/tests.py) checks that a response with a message sets no `messages` cookie and that the next page still shows it.

## Shared keys

Every page of one site shares one storage. Django Admin runs on the same site and keeps its own theme under the key `theme`, with the values `auto`, `light`, and `dark`. Our [theme.js](../../../../static/js/theme.js) accepts only `light` and `dark` and treats anything else as "not chosen", so `auto` from the admin means the system theme. A value from storage is input that another script or the user may have written, and a script should check it the way a view checks request parameters.

## Further reading

- https://developer.mozilla.org/en-US/docs/Web/API/Window/localStorage
- https://developer.mozilla.org/en-US/docs/Web/API/Document/currentScript
- https://developer.mozilla.org/en-US/docs/Web/API/Location/replace
- https://developer.mozilla.org/en-US/docs/Web/API/Window/sessionStorage
- https://docs.djangoproject.com/en/6.1/ref/contrib/messages/#storage-backends
