"""Disposable Rauthy UI registration + real authorization-code/S256 PKCE.

No admin privileges, database access, SMTP, browser profile reuse or credential files.
The browser is optional and is loaded only for an explicitly requested local test run.
"""
import base64
import hashlib
import json
import os
import secrets
import string
import time
import urllib.parse as url
import urllib.request as http
import uuid
from collections import Counter
from contextlib import contextmanager

ISSUER = 'http://localhost:8081/auth/v1/'
API_BASE = 'http://127.0.0.1:8080'
CLIENT = 'notes-cli'
REDIRECT = 'http://127.0.0.1:8765/callback'


class AuthUnavailable(Exception):
    """Only fixed, credential-free diagnostics may leave this module."""


class NoRedirect(http.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def b64(data):
    return base64.urlsafe_b64encode(data).rstrip(b'=').decode('ascii')


def fetch_json(endpoint, data=None, token=None):
    headers = {'Accept': 'application/json'}
    if data is not None:
        data = url.urlencode(data).encode('ascii')
        headers['Content-Type'] = 'application/x-www-form-urlencoded'
    if token:
        headers['Authorization'] = 'Bearer ' + token
    try:
        opener = http.build_opener(http.ProxyHandler({}), NoRedirect())
        with opener.open(http.Request(endpoint, data=data, headers=headers), timeout=15) as response:
            raw = response.read(262145)
        if len(raw) > 262144:
            raise ValueError('oversized response')
        result = json.loads(raw)
        if not isinstance(result, dict):
            raise ValueError('not a JSON object')
        return result
    except http.HTTPError as error:
        raise AuthUnavailable(f'Local identity or API request failed (HTTP {error.code})') from None
    except Exception:
        raise AuthUnavailable('Local identity or API request failed') from None


def discovery():
    doc = fetch_json(ISSUER + '.well-known/openid-configuration')
    if any(doc.get(k) != v for k, v in {
        'issuer': ISSUER, 'authorization_endpoint': ISSUER + 'oidc/authorize',
        'token_endpoint': ISSUER + 'oidc/token',
    }.items()):
        raise AuthUnavailable('Unexpected local OIDC discovery endpoints')
    if fetch_json(API_BASE + '/health/ready') != {'status': 'ready'}:
        raise AuthUnavailable('Notes API is not ready')
    return doc


def callback_code(location, state):
    parts = url.urlsplit(location)
    if url.urlunsplit((parts.scheme, parts.netloc, parts.path, '', '')) != REDIRECT or parts.fragment:
        raise AuthUnavailable('Unexpected OIDC callback location')
    q = url.parse_qs(parts.query, keep_blank_values=True)
    if ('error' in q or len(q.get('state', [])) != 1 or
            not secrets.compare_digest(q['state'][0], state) or
            len(q.get('code', [])) != 1 or not q['code'][0]):
        raise AuthUnavailable('OIDC callback rejected or state mismatch')
    return q['code'][0]


def password():
    # Standard policy: at least three from each character class; random order.
    chars = [secrets.choice(group) for group in (string.ascii_uppercase, string.ascii_lowercase, string.digits, '!@#$%&*') for _ in range(4)]
    chars.extend(secrets.choice(string.ascii_letters + string.digits) for _ in range(16))
    secrets.SystemRandom().shuffle(chars)
    return ''.join(chars)


@contextmanager
def isolated_page(browser, *, callback=False):
    context = browser.new_context(locale='en-US', service_workers='block', accept_downloads=False)
    try:
        issuer = url.urlsplit(ISSUER)
        def restrict(route):
            u = url.urlsplit(route.request.url)
            if (u.scheme, u.netloc) == (issuer.scheme, issuer.netloc) and u.path.startswith('/auth/v1/'):
                route.continue_()
            elif callback and route.request.is_navigation_request() and route.request.method == 'GET' and url.urlunsplit((u.scheme, u.netloc, u.path, '', '')) == REDIRECT:
                # Intercept the registered loopback redirect in the isolated browser;
                # no callback listener or external network connection is necessary.
                route.fulfill(status=200, content_type='text/plain', body='Local authorization callback received')
            else:
                route.abort()
        context.route('**/*', restrict)
        page = context.new_page()
        page.set_default_timeout(30000)
        yield page
    finally:
        context.close()


class BrowserDiagnostics:
    """Bounded, fixed-label diagnostics only: never include URLs, form values,
    error text, console messages, response bodies, screenshots or tokens."""
    def __init__(self, page):
        self.page = page
        self.stage = 'page navigation'
        self.events = Counter()
        self.status = {}
        page.on('pageerror', lambda _: self.events.update(['script_errors']))
        page.on('requestfailed', lambda _: self.events.update(['request_failures']))
        page.on('response', self.response)

    def response(self, response):
        parts = url.urlsplit(response.url)
        issuer = url.urlsplit(ISSUER)
        if (parts.scheme, parts.netloc) != (issuer.scheme, issuer.netloc):
            return
        labels = {issuer.path + 'users/register': 'registration',
                  issuer.path + 'oidc/authorize': 'authorization',
                  issuer.path + 'tos/latest': 'terms', issuer.path + 'pow': 'proof_of_work'}
        label = labels.get(parts.path.rstrip('/'))
        method = response.request.method
        if label and method in ('GET', 'POST'):
            self.status[f'{label}_{method}'] = response.status
        elif response.status >= 400:
            self.events['other_http_errors'] += 1

    def error(self, reason):
        # Fixed labels and integer values are safe to expose in CI reports.
        info = ', '.join(f'{key}={value}' for key, value in sorted(self.status.items()))
        counts = ', '.join(f'{key}={self.events[key]}' for key in
                           ('script_errors','request_failures','other_http_errors'))
        return AuthUnavailable(f'Auto-auth {self.stage}: {reason} ({info + ", " if info else ""}{counts})')

    @contextmanager
    def step(self, stage):
        self.stage = stage
        try:
            yield
        except AuthUnavailable:
            raise
        except Exception as error:
            # Playwright's exception text may contain credentials and callback codes.
            kind = 'timed out' if type(error).__name__ == 'TimeoutError' else 'browser operation failed'
            raise self.error(kind) from None

    def navigate(self, endpoint):
        with self.step('page navigation'):
            response = self.page.goto(endpoint, wait_until='domcontentloaded')
            if response is not None:
                self.response(response)
            if response is None or not response.ok:
                raise self.error('identity page did not return success')
            expected = url.urlsplit(endpoint)
            actual = url.urlsplit(self.page.url)
            if (actual.scheme, actual.netloc, actual.path.rstrip('/')) != (expected.scheme, expected.netloc, expected.path.rstrip('/')):
                raise self.error('identity page redirected unexpectedly')


def register(browser, email, pwd):
    # Wait for the dynamic immediate-registration template before filling any
    # credentials: Rauthy's configuration effect initializes its form values.
    with isolated_page(browser) as page:
        diag = BrowserDiagnostics(page)
        diag.navigate(ISSUER + 'users/register')
        email_field = page.locator('form input[name="email"]:visible')
        passwords = page.locator('form input[autocomplete="new-password"]:visible')
        with diag.step('registration email field'):
            email_field.wait_for()
        with diag.step('registration password fields (immediate registration)'):
            passwords.nth(1).wait_for()
            if passwords.count() != 2:
                raise diag.error('expected exactly two password fields')
        with diag.step('registration form values'):
            email_field.fill(email)
            passwords.nth(0).fill(pwd)
            passwords.nth(1).fill(pwd)
            for name, value in [('given_name','Notes'), ('family_name','Test'), ('preferred_username',email.split('@')[0].replace('-',''))]:
                field = page.locator(f'form input[name="{name}"]:visible')
                if field.count() == 1:
                    field.fill(value)
            # Verify browser validity and detect a hydration reset without
            # returning any actual form contents to diagnostics.
            if (email_field.input_value() != email or
                    any(passwords.nth(i).input_value() != pwd for i in (0, 1))):
                raise diag.error('form values changed while rendering')
            if not page.locator('form').evaluate('(f) => f.checkValidity()'):
                raise diag.error('registration form has invalid or missing required fields')
        with diag.step('registration submission (terms and proof of work)'):
            with page.expect_response(lambda r: r.url == ISSUER + 'users/register' and r.request.method == 'POST', timeout=90000) as pending:
                page.locator('form button[type="submit"]:visible').click()
            if not pending.value.ok:
                raise diag.error(f'Rauthy rejected registration (HTTP {pending.value.status})')


def login(browser, doc, email, pwd):
    verifier = b64(secrets.token_bytes(48))
    state = secrets.token_urlsafe(32)
    params = {'client_id': CLIENT, 'redirect_uri': REDIRECT, 'response_type': 'code',
              'scope': 'openid', 'state': state, 'code_challenge_method': 'S256',
              'code_challenge': b64(hashlib.sha256(verifier.encode('ascii')).digest())}
    with isolated_page(browser, callback=True) as page:
        diag = BrowserDiagnostics(page)
        diag.navigate(doc['authorization_endpoint'] + '?' + url.urlencode(params))
        with diag.step('login email field'):
            page.locator('form input[name="email"]:visible').fill(email)
        submit = page.locator('form button[type="submit"]:visible')
        pwd_field = page.locator('form input[name="password"]:visible')
        with diag.step('login password prompt'):
            if not pwd_field.is_visible():
                submit.click()
                pwd_field.wait_for(timeout=60000)
        with diag.step('login password submission'):
            pwd_field.fill(pwd)
            submit.click()
        with diag.step('OIDC callback'):
            page.wait_for_url(lambda location: location.startswith(REDIRECT + '?'), timeout=90000)
            code = callback_code(page.url, state)
    started = time.monotonic()
    result = fetch_json(doc['token_endpoint'], {'grant_type':'authorization_code', 'client_id':CLIENT,
                       'redirect_uri':REDIRECT, 'code':code, 'code_verifier':verifier})
    token, expires = result.get('access_token'), result.get('expires_in')
    if (result.get('token_type', '').lower() != 'bearer' or not isinstance(token, str) or
            not token or not isinstance(expires, int) or isinstance(expires, bool) or not 60 < expires <= 300):
        raise AuthUnavailable('Unexpected access token response or lifetime')
    # Validate the real bearer at the application, not by trusting an unverified JWT.
    identity = fetch_json(API_BASE + '/api/v1/identity', token=token)
    profile = fetch_json(API_BASE + '/api/v1/users/me', token=token)
    subject = identity.get('subject')
    if identity.get('issuer') != ISSUER or not isinstance(subject, str) or not subject:
        raise AuthUnavailable('API did not confirm the expected OIDC identity')
    uid = str(uuid.UUID(profile['id']))
    return token, started + expires, (subject, uid)


class AutoAuth:
    """Mapping-like token provider. Reauthenticate before expiry, never replay writes."""
    def __init__(self, *, browser_factory=None, clock=time.monotonic, emit=lambda _:None):
        self.factory, self.clock, self.emit = browser_factory, clock, emit
        self.browser = self.driver = self.doc = None
        self.accounts = {}
        self.tokens = {}
        self.identities = {}
        self.failures = {}
        self.start_error = None
        run = secrets.token_hex(12)
        for actor in 'ABC':
            self.accounts[actor] = (f'api-test-{run}-{actor.lower()}@notes.invalid', password())

    def __enter__(self):
        return self

    def __exit__(self, *args):
        try:
            if self.browser: self.browser.close()
        except Exception:
            pass
        finally:
            try:
                if self.driver: self.driver.stop()
            except Exception:
                pass
            self.tokens.clear()
            self.accounts.clear()
        return False

    def start(self):
        if self.start_error:
            raise AuthUnavailable(self.start_error)
        if self.browser:
            return
        try:
            self.doc = discovery()
            if self.factory:
                self.browser = self.factory()
            else:
                # Prevent opt-in driver tracing from recording credentials.
                if os.environ.get('DEBUG') or os.environ.get('PWDEBUG'):
                    raise AuthUnavailable('Unset DEBUG and PWDEBUG before automated login')
                from playwright.sync_api import sync_playwright
                self.driver = sync_playwright().start()
                self.browser = self.driver.chromium.launch(headless=True, args=['--no-proxy-server', '--disable-background-networking'])
        except AuthUnavailable as error:
            self.start_error = str(error)
            raise
        except Exception:
            self.start_error = 'Headless browser unavailable; install the auto-auth requirements and Chromium (see API_TESTING.md)'
            raise AuthUnavailable(self.start_error) from None

    def get(self, actor):
        if actor not in self.accounts:
            raise AuthUnavailable('Unknown disposable test actor')
        if actor in self.failures:
            raise AuthUnavailable(self.failures[actor])
        cached = self.tokens.get(actor)
        if cached and cached[1] - self.clock() > 60:
            return cached[0]
        stage = 'initialization'
        try:
            self.start()
            email, pwd = self.accounts[actor]
            if actor not in self.identities:
                self.emit(f'Auto-auth: registering disposable actor {actor}')
                stage = 'registration form'
                register(self.browser, email, pwd)
            else:
                self.emit(f'Auto-auth: renewing actor {actor} by PKCE login')
            stage = 'OIDC login and token verification'
            token, expiry, identity = login(self.browser, self.doc, email, pwd)
            if expiry - self.clock() <= 60:
                raise AuthUnavailable('Insufficient token lifetime after login')
            if (actor in self.identities and self.identities[actor] != identity or
                    any(k != actor and (v[0] == identity[0] or v[1] == identity[1]) for k,v in self.identities.items())):
                raise AuthUnavailable('Disposable account identity mismatch')
            self.identities[actor] = identity
            self.tokens[actor] = (token, expiry)
            return token
        except AuthUnavailable as error:
            self.failures[actor] = str(error)
        except Exception:
            # Browser errors may include field values and authorization URLs.
            self.failures[actor] = f'Auto-auth {stage} failed; inspect local service logs privately'
        raise AuthUnavailable(self.failures[actor]) from None
