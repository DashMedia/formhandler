"""Tests a built FormHandler package on a real MODX site.

run.py upgrade|fresh <site folder> <stand-ins folder> <new package> [<0.4.1 package>]

upgrade: 0.4.1 working, then broken by UpgradeMODX's Guzzle7, then repaired by the new package.
fresh:   the new package alone on a blank site.
"""
import email, http.cookiejar, json, pathlib, re, shutil, subprocess, sys, time, urllib.error, urllib.parse, urllib.request, uuid

scenario, site, standins, package = sys.argv[1], *map(pathlib.Path, sys.argv[2:5])
old_package = pathlib.Path(sys.argv[5]) if len(sys.argv) > 5 else None
HERE, BASE = pathlib.Path(__file__).parent, "http://localhost:8080"
requests_log, mode = standins / "requests.jsonl", standins / "mode.json"
modx_log, php_log = site / "core/cache/logs/error.log", standins / "php-error.log"
CUSTOMER = {"name": "Test Person", "email_address": "customer@example.test", "phone": "0400000000", "message": "Hello there"}
SECRETS = ["customer@example.test", "Test Person", "0400000000", "Hello there", "test-cm-key", "wrong-key", "test-postmark-token", "pat.o'", "brien"]
failures, passed = [], 0


def check(label, condition, detail=""):
    global passed
    if condition:
        passed += 1
        print("  ok   " + label)
    else:
        failures.append(label)
        print(f"  FAIL {label}\n       {str(detail)[:1500]}")


def heading(text):
    print("\n" + text, flush=True)


def modx(command, *args, ok=True):
    result = subprocess.run(["php", str(HERE / "site.php"), str(site), command, *map(str, args)], capture_output=True, text=True)
    if "\nJSON:" not in result.stdout:
        if ok:
            sys.exit(f"site.php {command} failed\n{result.stdout[-3000:]}\n{result.stderr[-3000:]}")
        return None
    return json.loads(result.stdout.rsplit("\nJSON:", 1)[1])


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def request(path, fields=None, files=None, opener=None):
    data, headers = None, {}
    if files:
        boundary = uuid.uuid4().hex
        data = b""
        for key, value in (fields or {}).items():
            data += f'--{boundary}\r\nContent-Disposition: form-data; name="{key}"\r\n\r\n{value}\r\n'.encode()
        for key, (name, content, kind) in files if isinstance(files, list) else files.items():
            data += f'--{boundary}\r\nContent-Disposition: form-data; name="{key}"; filename="{name}"\r\nContent-Type: {kind}\r\n\r\n'.encode() + content + b"\r\n"
        data += f"--{boundary}--\r\n".encode()
        headers["Content-Type"] = "multipart/form-data; boundary=" + boundary
    elif fields is not None:
        data = urllib.parse.urlencode(fields).encode()
    opener = opener or urllib.request.build_opener(NoRedirect)
    try:
        response = opener.open(urllib.request.Request(BASE + path, data, headers), timeout=300)
    except urllib.error.HTTPError as error:
        response = error
    return response.status if hasattr(response, "status") else response.code, response.headers, response.read().decode(errors="replace")


def submit(extra=None, files=None, drop=()):
    """Posts a form to its thank-you page, as the sites do. Returns status, location, page, API calls, new log text."""
    requests_log.write_text("")
    for path in (modx_log, php_log):
        if path.exists():
            path.write_text("")
    fields = {"formhandler": "1", **CUSTOMER, **(extra or {})}
    status, headers, page = request("/thank-you", {k: v for k, v in fields.items() if k not in drop}, files)
    calls = [json.loads(line) for line in requests_log.read_text().splitlines()]
    logs = "".join(p.read_text(errors="replace") for p in (modx_log, php_log) if p.exists())
    return status, headers.get("Location"), page, calls, logs


def set_mode(**values):
    mode.write_text(json.dumps(values))


def of(calls, kind):
    tests = {"postmark": lambda c: c["host"] == "api.postmarkapp.com", "mail": lambda c: c["host"] == "mail",
             "subscribe": lambda c: c["host"] == "api.createsend.com" and "/subscribers/" in c["path"] and c["method"] == "POST",
             "cm-email": lambda c: c["host"] == "api.createsend.com" and "/transactional/" in c["path"]}
    return [c for c in calls if tests[kind](c)]


def accepted(label, status, location):
    check(f"{label}: visitor goes to the thank-you page", status == 302 and location == "/thank-you", (status, location))


def told_not_sent(label, status, page):
    check(f"{label}: visitor is told it was not sent", status == 500 and "Your form was not sent" in page and "phone or email us" in page and "PAGE Thank you" not in page, (status, page[:600]))


def log_is_safe(label, logs):
    found = [s for s in SECRETS if s in logs]
    check(f"{label}: log holds no customer details or keys", not found, (found, logs))


def base_settings():
    modx("set", "friendly_urls", 1, "use_alias_path", 0, "mail_use_smtp", 1, "mail_smtp_hosts", "127.0.0.1", "mail_smtp_port", 2525,
         "mail_smtp_auth", 0, "mail_smtp_prefix", "", "mail_smtp_autotls", 0)
    modx("page", "Thank you", "thank-you")


def formhandler_settings():
    modx("set", "formhandler.send_email", 1, "formhandler.to_email", "office@example.test", "formhandler.from_address", "site@example.test",
         "formhandler.email_subject", "Website enquiry", "formhandler.default_send_type", "postmark", "formhandler.postmark_token", "test-postmark-token",
         "formhandler.postmark_sender", "sender@example.test", "formhandler.subscribe", 1, "formhandler.cm_api_key", "test-cm-key",
         "formhandler.cm_list_id", "list1", "formhandler.cm_default_template", "template1")


def upload_through_manager(expect_refusal=False, locked_file=None):
    """The route a person takes: Extras > Installer > Upload a package, then Install."""
    jar = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
    request("/manager/", opener=opener)
    request("/manager/", {"login_context": "mgr", "modahsh": "", "username": "tester", "password": "test-only-password", "login": "1", "returnUrl": "/manager/"}, opener=opener)
    _, _, page = request("/manager/?a=workspaces", opener=opener)
    token = re.search(r"modx[0-9a-f]{10,}\.[0-9]+_[0-9a-zA-Z.]+", page)
    if not token:
        sys.exit("Could not sign in to the test manager\n" + page[:1500])

    def connector(action, files=None, **fields):
        _, _, body = request("/connectors/index.php", {"action": action, "HTTP_MODAUTH": token.group(0), **fields}, files, opener)
        try:
            return json.loads(body)
        except ValueError:
            sys.exit(f"{action} gave no usable answer\n{body[:1500]}")

    signature = package.name[: -len(".transport.zip")]
    result = connector("workspace/packages/upload", {"file": (package.name, package.read_bytes(), "application/zip")})
    check("manager accepts the uploaded package", result["success"], result)
    connector("workspace/packages/scanlocal")
    needs = connector("workspace/packages/getdependencies", signature=signature)
    print("       requirements shown by the Installer:", [(d["name"], d["constraints"], "installed" if d["installed"] else "missing") for d in needs["results"]])
    result = connector("workspace/packages/install", signature=signature)
    if locked_file:
        check("manager refuses it while a file can't be replaced", not result["success"], result)
        check("reason logged", "Nothing was installed, because MODX is not allowed to change" in modx_log.read_text(errors="replace"), modx_log.read_text(errors="replace")[-1500:])
        return
    if expect_refusal:
        check("manager refuses it while Guzzle7 is missing", not result["success"], result)
        check("nothing was installed", not (site / "core/components/formhandler").exists() and not modx("settings", "formhandler."))
        modx("install-from-modx.com", "guzzle7-7.8.2-pl")
        result = connector("workspace/packages/install", signature=signature)
    check("manager installs it", result["success"], result)


def test_new_version():
    version = package.name.split("-")[1]
    guzzle = ["GuzzleHttp\\ClientInterface", "GuzzleHttp\\Client", "GuzzleHttp\\HandlerStack", "GuzzleHttp\\Handler\\Proxy", "GuzzleHttp\\Psr7\\Response", "GuzzleHttp\\Promise\\Promise"]

    heading("One copy of Guzzle")
    files = modx("class-files", *guzzle, "Postmark\\PostmarkClient")
    check("every Guzzle file comes from the Guzzle7 extra", all((files[c] or "").startswith("components/guzzle7/") for c in guzzle), files)
    check("Postmark's library comes from FormHandler", (files["Postmark\\PostmarkClient"] or "").startswith("components/formhandler/"), files)
    component = site / "core/components/formhandler"
    left = sorted(str(p.relative_to(component / "vendor")) for p in (component / "vendor").glob("*/*") if p.is_dir() and p.parent.name != "composer")
    check("only the two needed libraries are left", left == ["campaignmonitor/createsend-php", "wildbit/postmark-php"], left)
    extra = [str(p) for name in ("tests", "samples") for p in (component / "vendor").glob(f"*/*/{name}")]
    check("no library tests or samples on the site", not extra, extra)
    check("Slack file is gone", not (component / "lib/Slack_Client.php").exists())

    heading("What is installed")
    settings, chunks, plugin = modx("settings", "formhandler."), modx("chunks"), modx("plugin")
    check("version setting", settings["formhandler.version"] == version, settings["formhandler.version"])
    check("the four chunks the settings name all exist", all(settings["formhandler." + k] in chunks for k in ("html_email", "html_field", "text_email", "text_field")), sorted(chunks))
    check("one plugin, on one event, with no Slack code", plugin["copies"] == 1 and plugin["events"] == ["OnWebPageInit"] and "slack" not in plugin["code"].lower(), plugin)
    check("email event is registered", plugin["email_event"] == 1, plugin)
    check("ten template variables", len(modx("tvs")) == 10, modx("tvs"))

    heading("Ordinary page")
    status, _, page = request("/thank-you")
    check("loads", status == 200 and "PAGE Thank you" in page, (status, page))

    set_mode()
    heading("Postmark")
    status, location, _, calls, logs = submit()
    accepted("Postmark", status, location)
    sent = of(calls, "postmark")
    check("one email sent, to the right place", len(sent) == 1 and sent[0]["body"]["To"] == "office@example.test" and sent[0]["token"] == "test-postmark-token", calls)
    if sent:
        body = sent[0]["body"]
        check("subject", body["Subject"] == "Website enquiry", body)
        check("HTML part has the enquiry", all(CUSTOMER[k] in body["HtmlBody"] for k in CUSTOMER), body)
        check("plain-text part has the enquiry and no HTML", all(CUSTOMER[k] in (body.get("TextBody") or "") for k in CUSTOMER) and "<p>" not in body["TextBody"], body)
    added = of(calls, "subscribe")
    check("contact added after the email", len(added) == 1 and calls.index(added[0]) > calls.index(sent[0]) if sent else False, calls)
    if added:
        check("contact has the right name, address and tracking value", (added[0]["body"]["Name"], added[0]["body"]["EmailAddress"], added[0]["body"]["ConsentToTrack"]) == (CUSTOMER["name"], CUSTOMER["email_address"], "Unchanged"), added)
    check("nothing logged", "[FormHandler]" not in logs and "Fatal" not in logs, logs)

    heading("Campaign Monitor refuses the contact")
    modx("set", "formhandler.cm_api_key", "wrong-key")
    status, location, _, calls, logs = submit()
    accepted("Refused contact", status, location)
    check("enquiry email still sent", len(of(calls, "postmark")) == 1, calls)
    check("reason logged", "[FormHandler] Contact not added to Email Manager" in logs and "code 50" in logs, logs)
    log_is_safe("Refused contact", logs)

    heading("Campaign Monitor refuses, on a page that stores extra fields")
    contact = modx("page", "Contact", "contact", "fh_cm_variables_to_store", "phone", "fh_email_subject", "Subject from the page")["id"]
    status, location, _, calls, logs = submit({"from_page": contact})
    accepted("Refused with extra fields", status, location)
    check("enquiry email still sent, with the page's own subject", [c["body"]["Subject"] for c in of(calls, "postmark")] == ["Subject from the page"], calls)
    check("reason logged", "code 50" in logs, logs)
    log_is_safe("Refused with extra fields", logs)

    heading("Campaign Monitor accepts extra fields")
    modx("set", "formhandler.cm_api_key", "test-cm-key")
    status, location, _, calls, logs = submit({"from_page": contact})
    accepted("Extra fields", status, location)
    added = of(calls, "subscribe")
    check("phone stored with the contact", bool(added) and {"Key": "phone", "Value": CUSTOMER["phone"]} in added[0]["body"].get("CustomFields", []), calls)

    heading("Campaign Monitor drops the connection")
    set_mode(cm="drop")
    status, location, _, calls, logs = submit()
    check("enquiry email still sent", len(of(calls, "postmark")) == 1, calls)
    accepted("Dropped connection", status, location)
    log_is_safe("Dropped connection", logs)

    heading("Postmark refuses the email")
    set_mode(postmark="refuse")
    status, _, page, calls, logs = submit()
    told_not_sent("Refused email", status, page)
    check("reason logged", "[FormHandler] Enquiry email not sent: Invalid 'From' address." in logs, logs)
    check("contact still added", len(of(calls, "subscribe")) == 1, calls)
    log_is_safe("Refused email", logs)
    set_mode(postmark="inactive")
    status, _, page, _, logs = submit()
    told_not_sent("Refused email that quotes the customer", status, page)
    check("reason logged, address masked", "Found inactive addresses: [address], [address]" in logs, logs)
    log_is_safe("Refused email that quotes the customer", logs)
    set_mode()

    heading("Guzzle7 is removed later")
    modx("guzzle7", "off")
    status, _, page = request("/thank-you")
    check("ordinary page still loads", status == 200 and "PAGE Thank you" in page, (status, page[:600]))
    status, _, page, calls, logs = submit()
    told_not_sent("No Guzzle7", status, page)
    check("reason logged", "Postmark needs the Guzzle7 extra" in logs, logs)
    modx("guzzle7", "on")
    status, location, _, calls, _ = submit()
    accepted("Guzzle7 back", status, location)

    heading("FormHandler's files are missing")
    component.rename(component.with_name("formhandler-away"))
    status, _, page = request("/thank-you")
    check("ordinary page still loads", status == 200 and "PAGE Thank you" in page, (status, page[:600]))
    status, _, page, calls, logs = submit()
    told_not_sent("Missing files", status, page)
    component.with_name("formhandler-away").rename(component)

    heading("Campaign Monitor stops answering")
    set_mode(cm="hang")
    started = time.time()
    status, location, _, calls, logs = submit()
    took = time.time() - started
    accepted("No answer", status, location)
    check("enquiry email still sent, visitor waits about 20 seconds at most", len(of(calls, "postmark")) == 1 and took < 30, (took, calls, logs))

    heading("Contact who is already on the list")
    set_mode(cm="existing")
    status, location, _, calls, logs = submit({"from_page": contact})
    accepted("Existing contact", status, location)
    fields = [(f["Key"], f["Value"]) for f in of(calls, "subscribe")[0]["body"]["CustomFields"]] if of(calls, "subscribe") else None
    check("keeps both old topics, phone number updated", fields == [("Topics", "Boats"), ("Topics", "Tides"), ("phone", CUSTOMER["phone"])], (fields, logs))
    set_mode(cm="existing-no-fields")
    status, location, _, calls, logs = submit()
    accepted("Existing contact, plain form", status, location)
    fields = [(f["Key"], f["Value"]) for f in of(calls, "subscribe")[0]["body"]["CustomFields"]] if of(calls, "subscribe") else None
    check("plain form: still updated, old values kept", fields == [("Topics", "Boats"), ("Topics", "Tides"), ("phone", "old number")], (fields, logs))
    set_mode()

    heading("Site's own mail (SMTP)")
    modx("set", "formhandler.default_send_type", "smtp")
    status, location, _, calls, logs = submit()
    accepted("SMTP", status, location)
    mails = of(calls, "mail")
    check("one email sent, to the right place", len(mails) == 1 and "office@example.test" in " ".join(mails[0]["to"]), (calls, logs))
    if mails:
        parts = {p.get_content_type(): p.get_payload(decode=True).decode() for p in email.message_from_string(mails[0]["message"]).walk() if not p.is_multipart()}
        check("HTML and plain-text parts both have the enquiry", all(CUSTOMER["message"] in parts.get(kind, "") for kind in ("text/html", "text/plain")), parts)
    check("contact added", len(of(calls, "subscribe")) == 1, calls)

    heading("Campaign Monitor email, with a file attached")
    modx("set", "formhandler.default_send_type", "campaignmonitor")
    status, location, _, calls, logs = submit(files={"photo": ("photo.txt", b"file contents", "text/plain")})
    accepted("Campaign Monitor email", status, location)
    sent = of(calls, "cm-email")
    check("one email accepted, with the file", len(sent) == 1 and sent[0]["body"]["ConsentToTrack"] == "Unchanged" and sent[0]["body"]["Attachments"][0]["Name"] == "photo.txt" and "[FormHandler]" not in logs, (calls, logs))
    several = [("photos[]", ("a.txt", b"first", "text/plain")), ("photos[]", ("b.txt", b"second", "text/plain")), ("photos[]", ("empty.txt", b"", "text/plain")), ("extra", ("", b"", "application/octet-stream"))]
    status, location, _, calls, logs = submit(files=several)
    accepted("Several files in one field", status, location)
    check("both files sent, empty ones skipped", [a["Name"] for c in of(calls, "cm-email") for a in c["body"]["Attachments"]] == ["a.txt", "b.txt"], (calls, logs))
    check("the empty file is named in the email", "Files not received" in json.dumps(of(calls, "cm-email")) and "empty.txt" in json.dumps(of(calls, "cm-email")), calls)
    status, location, _, calls, logs = submit(files=[("photos[]", ("", b"", "application/octet-stream"))])
    accepted("Several-file field left empty", status, location)
    check("email still sent", len(of(calls, "cm-email")) == 1, (calls, logs))
    status, location, _, calls, logs = submit(files=[("photos[]", ("a.txt", b"first", "text/plain")), ("photos[]", ("big [[+subject]].jpg", b"0" * (9 * 1024 * 1024), "image/jpeg"))])
    accepted("One file too large", status, location)
    sent = [c["body"] for c in of(calls, "cm-email")]
    check("the other file is sent, and the email names the missing one", len(sent) == 1 and [a["Name"] for a in sent[0]["Attachments"]] == ["a.txt"] and "big ___subject__.jpg (too large)" in json.dumps(sent[0]), (json.dumps(sent)[:1500], logs))
    modx("set", "formhandler.default_send_type", "postmark")
    status, location, _, calls, logs = submit(files={"photo": ("site.jpg", b"photo", "image/jpeg"), "other": ("", b"", "application/octet-stream")})
    accepted("Postmark, with a file attached", status, location)
    body = of(calls, "postmark")[0]["body"] if of(calls, "postmark") else {}
    check("email names the file it can't carry, in both parts", all("Files not received" in body.get(k, "") and "site.jpg" in body.get(k, "") for k in ("HtmlBody", "TextBody")), (body, logs))
    status, _, _, calls, _ = submit()
    check("no such note without files", "Files not received" not in json.dumps(of(calls, "postmark")), calls)

    heading("Two-step form")
    status, _, _, calls, logs = submit({"fh_2step": "1"})
    check("step 1: page loads, contact added as Incomplete, no email", status == 200 and not of(calls, "postmark") and any(f["Value"] == "Incomplete" for f in of(calls, "subscribe")[0]["body"]["CustomFields"]), (status, calls, logs))
    status, location, _, calls, logs = submit({"fh_2step": "2"})
    accepted("Step 2", status, location)
    check("step 2: email sent, contact marked Complete", len(of(calls, "postmark")) == 1 and any(f["Value"] == "Complete" for f in of(calls, "subscribe")[0]["body"]["CustomFields"]), calls)

    heading("Odd submissions")
    status, location, _, calls, _ = submit({"from_page": "99999"})
    accepted("Form on a deleted page", status, location)
    check("deleted page: email still sent", len(of(calls, "postmark")) == 1, calls)
    status, _, page, calls, logs = submit(files={"photo": ("big.jpg", b"0" * (33 * 1024 * 1024), "image/jpeg")})
    check("files over the server's limit: visitor is told, and it is logged", status == 413 and "too large" in page and "PAGE Thank you" not in page and "larger than the server allows" in logs, (status, page[:600], logs[-800:]))
    status, _, page = request("/thank-you", {}, {"nothing": ("", b"", "application/octet-stream")})
    check("another add-on's nearly empty upload is left alone", status == 200 and "PAGE Thank you" in page, (status, page[:600]))
    boundary = "x" * 20
    empty = urllib.request.Request(BASE + "/thank-you", f"--{boundary}--\r\n".encode(), {"Content-Type": "multipart/form-data; boundary=" + boundary})
    response = urllib.request.urlopen(empty, timeout=60)
    check("and so is one with no fields at all", response.status == 200 and "PAGE Thank you" in response.read().decode())

    heading("Email switched off (mailing list only)")
    modx("set", "formhandler.send_email", 0)
    status, location, _, calls, _ = submit()
    accepted("List only", status, location)
    check("contact added, no email", len(of(calls, "subscribe")) == 1 and not of(calls, "postmark"), calls)
    modx("set", "formhandler.cm_api_key", "wrong-key")
    status, _, page, _, logs = submit()
    told_not_sent("List only, contact refused", status, page)
    modx("set", "formhandler.cm_api_key", "test-cm-key")
    status, _, page, _, logs = submit({"from_page": "99999"})
    told_not_sent("Deleted page, email off by default", status, page)
    check("deleted page is logged", "from page 99999, which no longer exists" in logs, logs)
    modx("set", "formhandler.store_in_session", 1)
    status, location, _, calls, logs = submit(drop=("email_address", "name"))
    accepted("No address, answers stored for the next page", status, location)
    check("and that is logged", "Its answers were only stored for the next page" in logs, logs)
    modx("set", "formhandler.store_in_session", 0)
    status, _, page, _, _ = submit(drop=("email_address", "name"))
    told_not_sent("No address, nothing stored", status, page)
    modx("set", "formhandler.subscribe", 0)
    status, location, _, calls, _ = submit()
    accepted("Email and list both switched off on purpose", status, location)
    modx("set", "formhandler.send_email", 1, "formhandler.subscribe", 1)

    heading("Odd submissions, continued")
    status, location, _, calls, _ = submit(drop=("email_address", "name"))
    accepted("No email address or name", status, location)
    check("no email address: enquiry sent, no contact added", len(of(calls, "postmark")) == 1 and not of(calls, "subscribe"), calls)
    status, _, page, calls, logs = submit({"email_address": "not-an-email"})
    check("bad email address: visitor is told, nothing sent", status == 400 and "Your form was not sent" in page and "email address does not look right" in page and "PAGE Thank you" not in page and not calls, (status, page[:600], calls, logs))
    status, location, _, calls, _ = submit({"email_address": "pat.o'brien@example.test"})
    accepted("Address with an apostrophe", status, location)
    check("apostrophe: sent and added as typed", len(of(calls, "postmark")) == 1 and [c["body"]["EmailAddress"] for c in of(calls, "subscribe")] == ["pat.o'brien@example.test"], calls)
    status, location, _, calls, _ = submit({"interests[]": "one"})
    accepted("Tick-box list", status, location)


def test_reinstall():
    component = site / "core/components/formhandler"
    heading("Clean-up step")
    old = component / "vendor/guzzlehttp/guzzle"
    loader = component / "vendor/composer/autoload_real.php"
    original = loader.read_bytes()
    old.mkdir(parents=True)
    (old / "old.php").write_text("<?php")
    loader.write_bytes(original + b"\n// not the shipped file\n")
    modx("after-install", HERE.parent / "_build/resolvers/after_install.php")
    check("deletes nothing while the new files are not proven", (old / "old.php").exists())
    loader.write_bytes(original)
    modx("after-install", HERE.parent / "_build/resolvers/after_install.php")
    check("then clears the old library", not old.parent.exists() and (component / "vendor/wildbit/postmark-php").exists())

    heading("Install again over a disabled plugin")
    check("plugin is disabled to start with", modx("plugin-disabled", 1) is True and modx("plugin-disabled") is True)
    modx("install-file", package)
    check("still disabled", modx("plugin-disabled") is True)
    modx("plugin-disabled", 0)
    modx("install-file", package)
    check("an enabled plugin stays enabled", modx("plugin-disabled") is False)
    status, location, _, calls, _ = submit()
    accepted("After reinstalling", status, location)


def test_upgrade():
    heading("0.4.1 on its own (how the sites used to be)")
    modx("install-file", old_package)
    formhandler_settings()
    set_mode()
    status, location, page, calls, logs = submit()
    accepted("0.4.1", status, location)
    if status == 404:
        sys.exit("The test site is not finding its pages:\n" + page[:1500])
    check("0.4.1 sends the email", len(of(calls, "postmark")) == 1, (calls, logs))

    modx("set", "formhandler.default_send_type", "smtp", "formhandler.cm_api_key", "wrong-key")
    status, _, _, calls, logs = submit()
    check("the older fault: a refused contact crashes the Slack step, no email, even without Guzzle7", status == 500 and not of(calls, "mail"), (status, calls, logs))
    print("       crash:", (re.findall(r"PHP Fatal error:.*", logs) or ["none"])[0][:260])
    modx("set", "formhandler.default_send_type", "postmark", "formhandler.cm_api_key", "test-cm-key")

    heading("0.4.1 after Guzzle7 and UpgradeMODX are added")
    modx("install-from-modx.com", "guzzle7-7.8.2-pl")
    modx("install-from-modx.com", "upgrademodx-2.3.8-pl")
    print("       packages:", modx("packages"))
    status, _, _, calls, logs = submit()
    check("the live fault: page crashes, no email", status == 500 and not of(calls, "postmark"), (status, calls, logs))
    check("with the same error as the live site", "GuzzleHttp\\Handler\\Proxy::wrapTlsFallback()" in logs, logs)

    heading("Upgrade, through the manager")
    modx("set-chunk", "fh_html_field_template", "<div>EDITED [[+title]]: [[+value]]</div>")
    modx("set-tv-caption", "fh_to_email", "Edited caption")
    component = site / "core/components/formhandler"
    locked = component / "vendor/composer/autoload_real.php"
    locked.chmod(0o444)
    upload_through_manager(locked_file=locked)
    locked.chmod(0o644)
    status, _, page = request("/thank-you")
    check("site still loads on the old version", status == 200 and "PAGE Thank you" in page and (component / "vendor/guzzlehttp").exists() and modx("settings", "formhandler.")["formhandler.version"] == "0.4.1", (status, page[:600]))
    old_page = modx("page", "Old contact page", "old-contact", "fh_email_subject", "Kept subject")["id"]
    before, plugin_before, tvs_before, chunks_before = modx("settings", "formhandler."), modx("plugin"), modx("tvs"), modx("chunks")
    upload_through_manager()

    heading("Going back: Uninstall, with the restore choice")
    modx("uninstall-restore", package.name[: -len(".transport.zip")])
    check("0.4.1's plugin, files and settings are back", modx("plugin")["code"] == plugin_before["code"] and (component / "vendor/guzzlehttp/guzzle/src/Client.php").exists() and (component / "lib/Slack_Client.php").exists() and modx("settings", "formhandler.") == before,
          (modx("settings", "formhandler."), sorted(p.name for p in component.glob("*"))))
    chunks_back, tvs_back, value_back = modx("chunks"), modx("tvs"), modx("page-tv", old_page, "fh_email_subject")
    check("existing chunks untouched, edits included", all(chunks_back.get(k) == v for k, v in chunks_before.items()), (chunks_before, chunks_back))
    check("only the two chunks 0.4.1 never had are left over", set(chunks_back) - set(chunks_before) == {"fh_text_email_template", "fh_text_field_template"}, set(chunks_back) ^ set(chunks_before))
    check("template variables untouched", tvs_back == tvs_before, (tvs_before, tvs_back))
    check("page values untouched", value_back == "Kept subject", value_back)
    modx("set", "formhandler.default_send_type", "smtp")
    status, location, _, calls, logs = submit()
    accepted("0.4.1 again, by SMTP", status, location)
    modx("set", "formhandler.default_send_type", "postmark")

    heading("Upgrade again")
    upload_through_manager()
    check("page values still there", modx("page-tv", old_page, "fh_email_subject") == "Kept subject")
    after, plugin_after, tvs_after, chunks_after = modx("settings", "formhandler."), modx("plugin"), modx("tvs"), modx("chunks")
    drop = lambda s: {k: v for k, v in s.items() if k != "formhandler.version"}
    check("every setting kept", drop(before) == drop(after), (before, after))
    check("every existing chunk kept, edits included", all(chunks_after.get(k) == v for k, v in chunks_before.items()), (chunks_before, chunks_after))
    check("template variables kept, edits included", tvs_before == tvs_after, (tvs_before, tvs_after))
    check("plugin updated in place", plugin_before["id"] == plugin_after["id"] and plugin_before["code"] != plugin_after["code"], plugin_after)
    check("UpgradeMODX and Guzzle7 still installed", sum(on for p, on in modx("packages").items() if p.startswith(("upgrademodx-", "guzzle7-"))) == 2, modx("packages"))
    _, _, _, calls, _ = submit()
    check("edited chunk used in the email", "EDITED" in "".join(c["body"]["HtmlBody"] for c in of(calls, "postmark")), calls)


base_settings()
if scenario == "upgrade":
    test_upgrade()
else:
    heading("New package on a blank site")
    upload_through_manager(expect_refusal=True)
    check("no default recipient", modx("settings", "formhandler.")["formhandler.to_email"] == "")
    formhandler_settings()
test_new_version()
test_reinstall()

print(f"\n{passed} passed, {len(failures)} failed")
for label in failures:
    print("  FAIL " + label)
sys.exit(bool(failures))
