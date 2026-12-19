(function () {
    if (window.__astroSpaInitialized) return;
    window.__astroSpaInitialized = true;

    const NO_SPA_PATTERN = /(\/reports\/.*-(pdf|csv|excel)\/|\/admin\/)/i;

    function getProgressBar() {
        let bar = document.getElementById('spaProgressBar');
        if (!bar) {
            bar = document.createElement('div');
            bar.id = 'spaProgressBar';
            bar.className = 'spa-progress-bar';
            document.body.appendChild(bar);
        }
        return bar;
    }

    function startProgress() {
        const bar = getProgressBar();
        bar.classList.add('active');
    }

    function stopProgress() {
        const bar = document.getElementById('spaProgressBar');
        if (!bar) return;
        bar.style.width = '100%';
        setTimeout(function () {
            bar.classList.remove('active');
            bar.style.width = '0';
        }, 180);
    }

    window.toggleSidebar = function (forceClose) {
        const shell = document.getElementById('sidebarShell');
        const backdrop = document.getElementById('sidebarBackdrop');
        if (!shell) return;
        const willOpen = forceClose === true ? false : !shell.classList.contains('open');
        shell.classList.toggle('open', willOpen);
        if (backdrop) backdrop.classList.toggle('show', willOpen);
    };

    function destroyActiveCharts() {
        if (!window.Chart || !window.Chart.instances) return;
        Object.values(window.Chart.instances).forEach(function (instance) {
            try {
                instance.destroy();
            } catch (_) {}
        });
    }

    function executeSpaScripts(rootEl) {
        const scripts = Array.from(rootEl.querySelectorAll('script[data-spa-exec="true"]'));
        scripts.forEach(function (oldScript) {
            const code = oldScript.textContent || '';
            if (!code.trim()) return;
            const s = document.createElement('script');
            s.textContent = '(function(){\n' + code + '\n})();';
            document.body.appendChild(s);
            s.remove();
        });
    }

    window.initAuthForms = function () {
        document.querySelectorAll('form[data-enter-nav="true"]').forEach(function (form) {
            if (form.dataset.enterBound === '1') return;
            form.dataset.enterBound = '1';

            const getFields = function () {
                return Array.from(
                    form.querySelectorAll(
                        'input:not([type="hidden"]):not([type="submit"]):not([type="button"]):not([disabled]), select:not([disabled]), textarea:not([disabled])'
                    )
                );
            };

            const fields = getFields();
            const firstInvalid = form.querySelector('.is-invalid');
            if (firstInvalid) {
                firstInvalid.focus();
            } else {
                const firstEmpty = fields.find(function (el) {
                    return el.type !== 'checkbox' && !el.value.trim();
                });
                if (firstEmpty) firstEmpty.focus();
            }

            form.addEventListener('input', function (e) {
                if (e.target && e.target.classList.contains('is-invalid')) {
                    e.target.classList.remove('is-invalid');
                }
            });

            form.addEventListener('keydown', function (e) {
                if (e.key !== 'Enter') return;
                const target = e.target;
                if (!target || target.tagName === 'TEXTAREA' || target.type === 'submit' || target.type === 'button') {
                    return;
                }

                const ordered = getFields();
                const idx = ordered.indexOf(target);
                if (idx === -1) return;

                if (target.type === 'checkbox') {
                    e.preventDefault();
                    if (!target.checked) {
                        target.checked = true;
                        target.dispatchEvent(new Event('change', { bubbles: true }));
                        const submitBtn = form.querySelector('button[type="submit"]');
                        if (submitBtn) submitBtn.focus();
                        return;
                    }
                } else if (idx < ordered.length - 1) {
                    const nextEl = ordered[idx + 1];
                    if (nextEl.type !== 'checkbox' || !nextEl.checked) {
                        e.preventDefault();
                        nextEl.focus({ preventScroll: false });
                        if (nextEl.type === 'checkbox') {
                            const box = nextEl.closest('.consent-box');
                            if (box) {
                                box.classList.add('consent-pulse');
                                setTimeout(function () { box.classList.remove('consent-pulse'); }, 900);
                            }
                        }
                        return;
                    }
                }

                const missing = ordered.find(function (el) {
                    if (el.type === 'checkbox') return el.required && !el.checked;
                    return el.required && !el.value.trim();
                });
                if (missing) {
                    e.preventDefault();
                    missing.classList.add('is-invalid');
                    missing.focus({ preventScroll: false });
                    if (missing.type === 'checkbox') {
                        const box = missing.closest('.consent-box');
                        if (box) {
                            box.classList.add('consent-pulse');
                            setTimeout(function () { box.classList.remove('consent-pulse'); }, 900);
                        }
                    }
                    return;
                }

                if (target.type === 'checkbox') {
                    form.requestSubmit();
                }
            });
        });
    };

    function swapDocument(htmlText) {
        const parser = new DOMParser();
        const nextDoc = parser.parseFromString(htmlText, 'text/html');

        destroyActiveCharts();
        window.toggleSidebar(true);

        if (nextDoc.title) {
            document.title = nextDoc.title;
        }

        const currentDash = document.getElementById('appDashboardShell');
        const nextDash = nextDoc.getElementById('appDashboardShell');

        if (currentDash && nextDash) {
            const curSidebar = document.getElementById('sidebarShell');
            const nxtSidebar = nextDoc.getElementById('sidebarShell');
            if (curSidebar && nxtSidebar) {
                curSidebar.innerHTML = nxtSidebar.innerHTML;
            }
            const curWorkspace = currentDash.querySelector('.main-workspace');
            const nxtWorkspace = nextDash.querySelector('.main-workspace');
            if (curWorkspace && nxtWorkspace) {
                curWorkspace.innerHTML = nxtWorkspace.innerHTML;
            }
            const curScripts = currentDash.querySelector('#spaExtraScripts');
            const nxtScripts = nextDash.querySelector('#spaExtraScripts');
            if (curScripts && nxtScripts) {
                curScripts.innerHTML = nxtScripts.innerHTML;
                executeSpaScripts(curScripts);
            } else {
                executeSpaScripts(currentDash);
            }
        } else {
            document.body.className = nextDoc.body.className;
            document.body.innerHTML = nextDoc.body.innerHTML;
            executeSpaScripts(document.body);
        }

        window.initAuthForms();
        window.scrollTo({ top: 0, left: 0, behavior: 'auto' });

        if (window.location.pathname !== '/' || window.location.search) {
            try {
                window.history.replaceState(null, '', '/');
            } catch (_) {}
        }
    }

    async function spaNavigate(url, fetchOptions) {
        startProgress();
        try {
            const opts = Object.assign({
                credentials: 'same-origin',
                redirect: 'follow',
                headers: { 'X-SPA-Nav': '1' }
            }, fetchOptions || {});

            const resp = await fetch(url, opts);
            const contentType = resp.headers.get('content-type') || '';
            if (!contentType.includes('text/html')) {
                window.location.href = url;
                return;
            }
            const html = await resp.text();
            swapDocument(html);
        } catch (err) {
            console.error('SPA navigation fallback:', err);
            window.location.href = url;
        } finally {
            stopProgress();
        }
    }

    // Delegated password eye toggle
    document.addEventListener('click', function (e) {
        const pwBtn = e.target.closest('[data-pw-toggle]');
        if (pwBtn) {
            const input = document.getElementById(pwBtn.getAttribute('data-pw-toggle'));
            if (!input) return;
            const icon = pwBtn.querySelector('i');
            const isHidden = input.type === 'password';
            input.type = isHidden ? 'text' : 'password';
            if (icon) {
                icon.classList.toggle('bi-eye', !isHidden);
                icon.classList.toggle('bi-eye-slash', isHidden);
            }
            pwBtn.setAttribute('aria-label', isHidden ? 'Hide password' : 'Show password');
            input.focus();
            return;
        }

        // Intercept internal links so URL always stays at /
        const link = e.target.closest('a[href]');
        if (!link) return;
        if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
        if (link.hasAttribute('download') || link.dataset.noSpa === 'true') return;
        if (link.target && link.target !== '_self') return;

        const rawHref = link.getAttribute('href') || '';
        if (!rawHref || rawHref.startsWith('#') || rawHref.startsWith('mailto:') || rawHref.startsWith('javascript:')) return;

        const resolved = new URL(link.href, window.location.origin);
        if (resolved.origin !== window.location.origin) return;
        if (NO_SPA_PATTERN.test(resolved.pathname)) return;

        e.preventDefault();
        spaNavigate(resolved.pathname + resolved.search);
    });

    // Intercept internal forms so URL always stays at /
    document.addEventListener('submit', function (e) {
        const form = e.target;
        if (!form || form.tagName !== 'FORM') return;
        if (form.dataset.noSpa === 'true') return;

        if (form.dataset.confirm && !window.confirm(form.dataset.confirm)) {
            e.preventDefault();
            return;
        }

        const rawAction = form.getAttribute('action') || window.location.pathname;
        const resolved = new URL(rawAction, window.location.origin);
        if (resolved.origin !== window.location.origin) return;
        if (NO_SPA_PATTERN.test(resolved.pathname)) return;

        e.preventDefault();

        const submitter = e.submitter || form.querySelector('button[type="submit"]');
        if (submitter && !submitter.disabled) {
            submitter.dataset.originalHtml = submitter.innerHTML;
            submitter.disabled = true;
            submitter.innerHTML = '<span class="spinner-border spinner-border-sm me-2" role="status" aria-hidden="true"></span>Please wait...';
        }

        const method = (form.getAttribute('method') || 'GET').toUpperCase();
        const formData = new FormData(form);
        if (submitter && submitter.name) {
            formData.append(submitter.name, submitter.value || '');
        }

        if (method === 'GET') {
            const params = new URLSearchParams(formData);
            const qs = params.toString();
            spaNavigate(resolved.pathname + (qs ? '?' + qs : ''));
        } else {
            spaNavigate(resolved.pathname + resolved.search, {
                method: 'POST',
                body: formData
            });
        }
    });

    document.addEventListener('DOMContentLoaded', function () {
        if (window.location.pathname !== '/' || window.location.search) {
            try {
                window.history.replaceState(null, '', '/');
            } catch (_) {}
        }
        window.initAuthForms();
    });
})();
