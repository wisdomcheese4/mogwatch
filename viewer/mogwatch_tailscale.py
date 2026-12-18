"""MogWatch viewer: phone & tablet page over Tailscale (1.12.0).

Tailscale (tailscale.com) is a free app that puts your own devices on a
private network of their own, wherever they are: the phone on mobile data
can reach the PC at home without the PC being opened to the internet. Each
device gets an address in 100.64.0.0/10 (and fd7a:115c:a1e0::/48 for IPv6),
and only devices signed in to your Tailscale account have one on your network.

The phone & tablet page only answers this PC, the home network and, when
"Also allow Tailscale" is ticked (Menu > Phone & tablet..., off to start
with), those Tailscale addresses. Anything else gets "not allowed" before it
reaches pairing. Pairing with the 6-digit code works the same either way.
Nothing here opens the page to the internet or touches the router, and
MogWatch doesn't talk to Tailscale: it only looks at which address a
request comes from, and which Tailscale address this PC has.

    allowed(address, tailscale_on)     the check every request goes through
    pc_addresses()                     this PC's Tailscale addresses (IPv4 first)
    PhoneSection(dialog)               the tick box, address and QR choice in the dialog
"""
import ipaddress
import socket

import tkinter as tk

import mogwatch_gamecmd as gamecmd

SETTING = 'webTailscale'
RANGES = (ipaddress.ip_network('100.64.0.0/10'), ipaddress.ip_network('fd7a:115c:a1e0::/48'))
REFUSED = 'MogWatch only answers your home network (and Tailscale, if you allow it on the PC).'


def _ip(address):
    try:
        ip = ipaddress.ip_address(str(address).split('%')[0])
    except ValueError:
        return None
    return ip.ipv4_mapped or ip if ip.version == 6 else ip


def is_tailscale(address):
    ip = _ip(address)
    return ip is not None and any(ip.version == n.version and ip in n for n in RANGES)


def allowed(address, tailscale_on):
    """Whether a request from `address` gets an answer: this PC and the home network always,
    Tailscale addresses only while it's allowed."""
    if is_tailscale(address):
        return bool(tailscale_on)
    return gamecmd.is_local_address(address)


def enabled(settings):
    return (settings or {}).get(SETTING) is True


def pc_addresses():
    """This PC's Tailscale addresses, IPv4 first (empty when Tailscale isn't running)."""
    found = []
    try:
        # A UDP "connect" sends nothing: it asks Windows which of the PC's addresses it would use to
        # reach Tailscale's own resolver address, which is the Tailscale one while Tailscale is up.
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.connect(('100.100.100.100', 53))
            found.append(s.getsockname()[0])
        finally:
            s.close()
    except OSError:
        pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None):
            found.append(info[4][0])
    except OSError:
        pass
    out = []
    for a in found:
        a = a.split('%')[0]
        if is_tailscale(a) and a not in out:
            out.append(a)
    return sorted(out, key=lambda a: ':' in a)


def url(address, port):
    return 'http://%s:%d/' % ('[%s]' % address if ':' in address else address, port)


class PhoneSection:
    """The Tailscale part of Menu > Phone & tablet...: the tick box (under "Let phones and tablets
    connect"), and while it's on, which address the QR code is for."""

    def __init__(self, dialog, load_settings, save_settings, colors, font):
        self.dialog, self.load_settings, self.save_settings = dialog, load_settings, save_settings
        self.c, self.font = colors, font
        self.var = tk.BooleanVar(value=enabled(load_settings()))
        self.show = tk.StringVar(value='tailscale' if self.var.get() else 'home')
        self.box = tk.Checkbutton(dialog, text='Also allow Tailscale (use it away from home)', variable=self.var,
                                  command=self._toggle, bg=colors['BG'], fg=colors['TEXT'],
                                  selectcolor=colors['PANEL_BG'], activebackground=colors['BG'],
                                  activeforeground=colors['TEXT'], font=(font, 9))

    def pack(self, **kw):
        self.box.pack(**kw)

    def _toggle(self):
        s = self.load_settings()
        s[SETTING] = bool(self.var.get())
        self.save_settings(s)
        web = self.dialog.app.web
        if web is not None:
            web.tailscale = s[SETTING]
        self.show.set('tailscale' if s[SETTING] else 'home')
        self.dialog._render()

    def urls(self, web, home_urls):
        """(the address for the QR code, every address to list, a note to show or '')."""
        if not self.var.get():
            return home_urls[0], home_urls, ''
        ts = [url(a, web.port) for a in pc_addresses() if ':' not in a]
        if not ts:
            return home_urls[0], home_urls, ('Tailscale is allowed, but this PC has no Tailscale address right now. '
                                             'Is Tailscale running and signed in on this PC?')
        if self.show.get() == 'tailscale':
            return ts[0], ts + home_urls, ''
        return home_urls[0], home_urls + ts, ''

    def chooser(self, parent):
        """The "QR code for: Home Wi-Fi / Tailscale" row, only while Tailscale is allowed and up."""
        if not self.var.get() or not [a for a in pc_addresses() if ':' not in a]:
            return
        c = self.c
        row = tk.Frame(parent, bg=c['PANEL_BG'])
        row.pack(anchor='w', padx=12, pady=(10, 0))
        tk.Label(row, text='QR code for:', bg=c['PANEL_BG'], fg=c['MUTED'], font=(self.font, 9)).pack(side='left')
        for value, label in (('home', 'Home Wi-Fi'), ('tailscale', 'Tailscale')):
            tk.Radiobutton(row, text=label, value=value, variable=self.show, command=self.dialog._render,
                           bg=c['PANEL_BG'], fg=c['TEXT'], selectcolor=c['BG'], activebackground=c['PANEL_BG'],
                           activeforeground=c['TEXT'], font=(self.font, 9)).pack(side='left', padx=(6, 0))

    def help_text(self):
        if self.var.get() and self.show.get() == 'tailscale':
            return ('Tailscale: the phone needs the Tailscale app, signed in to the same Tailscale account as this '
                    'PC (Wi-Fi or mobile data both work). If it can\'t connect, Windows Firewall may be blocking '
                    'MogWatch on the Tailscale network: allow it there.')
        return ''
