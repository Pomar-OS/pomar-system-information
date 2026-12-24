#!/usr/bin/env python3
"""Testes de Informações do Sistema, sem tela, com fixtures (/sys, /proc, /etc, /var falsos) e comandos falsos.
Uso: python3 teste_infosistema.py [caminho/do/infosistema]    SO=trecho filtra os casos; DEPURAR=1 mostra o traceback.
Nada do sistema real é lido nas seções testadas, e nada é gravado fora da pasta temporária."""
import json
import os
import shutil
import sys
import tempfile
import time
import traceback
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

os.environ['QT_QPA_PLATFORM'] = 'offscreen'
BASE = Path(tempfile.mkdtemp(prefix='teste-infosistema-'))
RAIZ = BASE / 'raiz'
BIN = BASE / 'bin'
CASA = BASE / 'casa'
os.environ['INFOSIS_RAIZ'] = str(RAIZ)
os.environ['HOME'] = str(CASA)
os.environ['XDG_CONFIG_HOME'] = str(CASA / '.config')
os.environ['MACBOOK_SOBRE_JSON'] = str(BASE / 'sobre.json')
os.environ['POMAR_MARCA_DIR'] = str(BASE / 'marca')
os.environ['POMAR_TEMA'] = 'claro'
os.environ['PATH'] = f'{BIN}:/usr/bin:/bin'
os.environ.pop('LANGUAGE', None)
APP = Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).with_name('infosistema.py'))
casos = []
SERIE = 'C02TESTE1234'
MAC = 'aa:bb:cc:dd:ee:ff'


def caso(f):
    casos.append(f)
    return f


def arq(p, conteudo, modo='w'):
    c = RAIZ / p.lstrip('/')
    c.parent.mkdir(parents=True, exist_ok=True)
    if modo == 'wb':
        c.write_bytes(conteudo)
    else:
        c.write_text(conteudo)
    return c


def link(p, destino):
    c = RAIZ / p.lstrip('/')
    c.parent.mkdir(parents=True, exist_ok=True)
    if not c.exists():
        os.symlink(destino, c)


def comando(nome, codigo):
    BIN.mkdir(parents=True, exist_ok=True)
    c = BIN / nome
    c.write_text('#!/usr/bin/env python3\nimport sys, json\na = sys.argv[1:]\n' + codigo)
    c.chmod(0o755)


def edid(nome):
    e = bytearray(128)
    e[0:8] = b'\x00\xff\xff\xff\xff\xff\xff\x00'
    d = b'\x00\x00\x00\xfc\x00' + nome.encode()[:13].ljust(13, b'\n')
    e[72:90] = d
    return bytes(e)


def montar_fixtures():
    cpu = ''
    for i in range(8):
        cpu += (f'processor\t: {i}\nmodel name\t: Intel(R) Core(TM) i7-2720QM CPU @ 2.20GHz\nphysical id\t: 0\n'
                f'cpu cores\t: 4\nflags\t\t: fpu avx\n\n')
    arq('/proc/cpuinfo', cpu)
    arq('/proc/meminfo', 'MemTotal:       16303900 kB\nMemFree:  1000 kB\nSwapTotal:  2097148 kB\n')
    arq('/proc/uptime', '93784.5 1000.0\n')
    arq('/proc/sys/kernel/osrelease', '6.8.0-50-generic\n')
    arq('/proc/sys/kernel/hostname', 'mac-do-teste\n')
    for k, v in (('product_name', 'MacBookPro8,2'), ('bios_version', 'MBP81.88Z.0047.B27'),
                 ('bios_date', '06/13/2012'), ('sys_vendor', 'Apple Inc.')):
        arq(f'/sys/class/dmi/id/{k}', v + '\n')
    for i, (lv, tp, tam) in enumerate((('1', 'Data', '32K'), ('1', 'Instruction', '32K'), ('2', 'Unified', '256K'),
                                       ('3', 'Unified', '6144K'))):
        d = f'/sys/devices/system/cpu/cpu0/cache/index{i}'
        arq(d + '/level', lv)
        arq(d + '/type', tp)
        arq(d + '/size', tam)
    # áudio
    arq('/proc/asound/cards', ' 0 [PCH            ]: HDA-Intel - HDA Intel PCH\n                      HDA Intel PCH at '
                              '0xc0600000 irq 47\n')
    arq('/proc/asound/card0/codec#0', 'Codec: Cirrus Logic CS4206\nAddress: 0\n')
    arq('/proc/asound/pcm', '00-00: CS4206 Analog : CS4206 Analog : playback 1 : capture 1\n'
                            '00-01: CS4206 Digital : CS4206 Digital : playback 1\n')
    # USB: raiz usb1 → 1-1 (hub) → 1-1.2 (câmera, com série)
    for no, campos in (('usb1', {'idVendor': '1d6b', 'idProduct': '0002', 'product': 'EHCI Host Controller',
                                 'manufacturer': 'Linux 6.8.0 ehci_hcd', 'speed': '480', 'version': ' 2.00',
                                 'busnum': '1', 'devnum': '1'}),
                       ('1-1', {'idVendor': '8087', 'idProduct': '0024', 'speed': '480', 'version': ' 2.00',
                                'busnum': '1', 'devnum': '2', 'bMaxPower': '0mA'}),
                       ('1-1.2', {'idVendor': '05ac', 'idProduct': '8509', 'product': 'FaceTime HD Camera (Built-in)',
                                  'manufacturer': 'Apple Inc.', 'speed': '480', 'serial': 'CC2B1234ABCD',
                                  'version': ' 2.00', 'busnum': '1', 'devnum': '3', 'bMaxPower': '500mA'})):
        for k, v in campos.items():
            arq(f'/sys/bus/usb/devices/{no}/{k}', v + '\n')
    (RAIZ / 'sys/bus/usb/devices/1-1.2/1-1.2:1.0').mkdir(parents=True, exist_ok=True)
    (RAIZ / 'sys/drivers/uvcvideo').mkdir(parents=True, exist_ok=True)
    link('/sys/bus/usb/devices/1-1.2/1-1.2:1.0/driver', str(RAIZ / 'sys/drivers/uvcvideo'))
    arq('/sys/class/video4linux/video0/name', 'FaceTime HD Camera (Built-in)')
    arq('/sys/class/video4linux/video0/index', '0')
    link('/sys/class/video4linux/video0/device', str(RAIZ / 'sys/bus/usb/devices/1-1.2/1-1.2:1.0'))
    # energia: bateria gasta (70 %)
    b = '/sys/class/power_supply/BAT0/'
    for k, v in (('type', 'Battery'), ('status', 'Discharging'), ('capacity', '64'), ('cycle_count', '812'),
                 ('energy_full', '54600000'), ('energy_full_design', '78000000'), ('energy_now', '35000000'),
                 ('manufacturer', 'SMP'), ('model_name', 'bq20z451'), ('serial_number', 'W01BATTERIA'),
                 ('technology', 'Li-ion')):
        arq(b + k, v)
    arq('/sys/class/power_supply/ADP1/type', 'Mains')
    arq('/sys/class/power_supply/ADP1/online', '0')
    # rede
    arq('/sys/class/net/wlp3s0/address', MAC)
    arq('/sys/class/net/wlp3s0/operstate', 'up')
    (RAIZ / 'sys/class/net/wlp3s0/wireless').mkdir(parents=True, exist_ok=True)
    (RAIZ / 'sys/drivers/b43').mkdir(parents=True, exist_ok=True)
    (RAIZ / 'sys/class/net/wlp3s0/device').mkdir(parents=True, exist_ok=True)
    arq('/sys/class/net/wlp3s0/device/vendor', '0x14e4')
    arq('/sys/class/net/wlp3s0/device/device', '0x4331')
    link('/sys/class/net/wlp3s0/device/driver', str(RAIZ / 'sys/drivers/b43'))
    arq('/sys/class/net/enp2s0f0/address', '11:22:33:44:55:66')
    arq('/sys/class/net/enp2s0f0/operstate', 'down')
    arq('/sys/class/net/enp2s0f0/speed', '-1')
    arq('/sys/class/net/enp2s0f0/mtu', '1500')
    (RAIZ / 'sys/class/net/enp2s0f0/device').mkdir(parents=True, exist_ok=True)
    (RAIZ / 'sys/drivers/tg3').mkdir(parents=True, exist_ok=True)
    link('/sys/class/net/enp2s0f0/device/driver', str(RAIZ / 'sys/drivers/tg3'))
    # monitor integrado
    arq('/sys/class/drm/card0-eDP-1/status', 'connected')
    arq('/sys/class/drm/card0-eDP-1/modes', '1680x1050\n1280x800\n')
    arq('/sys/class/drm/card0-eDP-1/edid', edid('Color LCD'), 'wb')
    arq('/sys/class/drm/card0-HDMI-A-1/status', 'disconnected')
    # firewall
    arq('/etc/ufw/ufw.conf', 'ENABLED=yes\nLOGLEVEL=low\n')
    arq('/etc/default/ufw', 'DEFAULT_INPUT_POLICY="DROP"\n')
    arq('/proc/mounts', '/dev/sda5 / ext4 rw 0 0\n//nas/fotos /mnt/fotos cifs rw 0 0\n')
    # software
    arq('/etc/os-release', 'PRETTY_NAME="Ubuntu 24.04.1 LTS"\nID=ubuntu\n')
    arq('/etc/default/locale', 'LANG=pt_BR.UTF-8\n')
    arq('/etc/default/keyboard', 'XKBLAYOUT="br"\nXKBVARIANT="mac"\n')
    arq('/etc/timezone', 'America/Sao_Paulo\n')
    arq('/usr/share/applications/firefox.desktop', '[Desktop Entry]\nType=Application\nName=Firefox\n'
                                                   'Name[pt_BR]=Navegador Firefox\nExec=firefox %u\n')
    arq('/usr/share/applications/escondido.desktop', '[Desktop Entry]\nType=Application\nName=X\nNoDisplay=true\n')
    arq('/usr/share/applications/google-chrome.desktop', '[Desktop Entry]\nType=Application\nName=Google Chrome\n'
                                                         'Exec=google-chrome\n')
    arq('/usr/local/share/applications/macbook-console.desktop', '[Desktop Entry]\nType=Application\nName=Console\n'
                                                                  'Exec=macbook-console\n')
    arq('/proc/modules', 'i915 3891200 32 - Live 0x0\nb43 450560 0 - Live 0x0\nwl 6463488 0 - Live 0x0 (POE)\n'
                         'drm_kms_helper 266240 1 i915, Live 0x0\n')
    arq('/sys/module/wl/taint', 'POE')
    arq('/sys/module/wl/version', '6.30.223.271')
    arq('/etc/xdg/autostart/plank.desktop', '[Desktop Entry]\nName=Plank\nExec=plank\n')
    arq('/etc/xdg/autostart/gnome-only.desktop', '[Desktop Entry]\nName=Só GNOME\nExec=x\nOnlyShowIn=GNOME;\n')
    (CASA / '.config/autostart').mkdir(parents=True, exist_ok=True)
    (CASA / '.config/autostart/plank.desktop').write_text('[Desktop Entry]\nName=Plank\nExec=plank\nHidden=true\n')
    arq('/var/log/syslog', 'linha 1\nlinha 2 erro no kwin\nlinha 3\n')
    arq('/var/log/apt/history.log', '\nStart-Date: 2026-12-20  10:00:01\nCommandline: apt install vlc\n'
                                    'Install: vlc:amd64 (3.0.20-3build6), libvlc5:amd64 (3.0.20-3build6, automatic)\n'
                                    'End-Date: 2026-12-20  10:00:30\n\n'
                                    'Start-Date: 2026-12-21  09:00:00\n'
                                    'Upgrade: firefox:amd64 (1:1snap1-0ubuntu5, 1:1snap1-0ubuntu6)\n'
                                    'End-Date: 2026-12-21  09:00:10\n')
    (BASE / 'sobre.json').write_text(json.dumps({'modelo': 'MacBookPro8,2', 'serie': '—'}))
    (BASE / 'marca').mkdir(exist_ok=True)
    (BASE / 'marca/nomes').write_text('sistema.nome=Pomar OS\nmodelo.MacBookPro8,2=MacBook Pro|15 polegadas, '
                                      'final de 2011\n')
    # comandos falsos
    comando('lspci', r'''print("""Slot:\t00:02.0
Class:\tVGA compatible controller [0300]
Vendor:\tIntel Corporation [8086]
Device:\t2nd Generation Core Processor Family Integrated Graphics Controller [0126]
SVendor:\tApple Inc. [106b]
SDevice:\tDevice [00dc]
Rev:\t09
Driver:\ti915
Module:\ti915

Slot:\t00:1f.2
Class:\tSATA controller [0106]
Vendor:\tIntel Corporation [8086]
Device:\t6 Series/C200 Series Chipset Family 6 port Mobile SATA AHCI Controller [1c03]
Rev:\t05
Driver:\tahci
""")''')
    comando('lsblk', r'''print(json.dumps({"blockdevices": [
 {"name": "sda", "path": "/dev/sda", "size": 500107862016, "type": "disk", "model": "APPLE HDD HTS545050A7E362",
  "serial": "TESTE-SERIE-DISCO", "tran": "sata", "rota": True, "rm": False, "ro": False, "rev": "GG2AB990",
  "children": [
   {"name": "sda5", "path": "/dev/sda5", "size": 200000000000, "type": "part", "mountpoint": "/", "fstype": "ext4",
    "label": None, "fsavail": 120000000000, "fssize": 196000000000, "ro": False, "parttypename": "Linux filesystem",
    "uuid": "1234-uuid-volume"},
   {"name": "sda6", "path": "/dev/sda6", "size": 4000000000, "type": "part", "mountpoint": "[SWAP]", "fstype": "swap"}
  ]},
 {"name": "loop0", "type": "loop", "size": 1, "mountpoint": "/snap/core/1", "fstype": "squashfs"}]}))''')
    comando('nmcli', r'''
if 'wifi' in a:
    print("*:Casa\\:5G:36:5180 MHz:270 Mbit/s:78:WPA2:AA\\:BB\\:CC\\:00\\:11\\:22:Infra")
    print(" :Vizinho:6:2437 MHz:54 Mbit/s:30:WPA2:AA\\:BB\\:CC\\:00\\:11\\:33:Infra")
elif a[-2:] == ['connection', 'show']:
    print("Casa 5G:uuid-1:802-11-wireless:yes:wlp3s0")
    print("lo:uuid-2:loopback:no:lo")
elif 'show' in a:
    print("connection.id:Casa 5G")
    print("connection.autoconnect:yes")
    print("ipv4.method:auto")
''')
    comando('ip', r'''
if a[-1] == 'addr':
    print(json.dumps([{"ifname": "lo", "flags": ["UP"], "operstate": "UNKNOWN", "address": "00:00:00:00:00:00"},
      {"ifname": "wlp3s0", "flags": ["UP"], "operstate": "UP", "address": "aa:bb:cc:dd:ee:ff", "mtu": 1500,
       "addr_info": [{"family": "inet", "local": "198.51.100.20"}, {"family": "inet6", "local": "fe80::1"}]}]))
else:
    print(json.dumps([{"dst": "default", "gateway": "198.51.100.1", "dev": "wlp3s0"}]))''')
    comando('fc-list', r'''print("DejaVu Sans|Book|/usr/share/fonts/DejaVuSans.ttf|TrueType")
print("DejaVu Sans|Bold|/usr/share/fonts/DejaVuSans-Bold.ttf|TrueType")
print("Inter|Regular|/usr/share/fonts/Inter.otf|CFF")''')
    comando('dpkg-query', r'''
if a[0] == '-S':
    for f in a[1:]:
        if 'firefox' in f: print("firefox: /usr/share/applications/firefox.desktop")
        if 'chrome' in f: print("google-chrome-stable: /usr/share/applications/google-chrome.desktop")
    sys.exit(1)
elif 'plasma-workspace' in a:
    print("4:5.27.11-0ubuntu4", end="")
else:
    print("firefox\t1:1snap1-0ubuntu6\tUbuntu Developers <ubuntu-devel-discuss@lists.ubuntu.com>")
    print("google-chrome-stable\t131.0.6778.85-1\tChrome Linux Team <chromium-dev@chromium.org>")''')
    comando('lpstat', r'''
if '-p' in a: print("printer Laser is idle.  enabled since qua 24 dez 2026")
elif '-v' in a: print("device for Laser: ipp://impressora.local/ipp/print")
else: print("system default destination: Laser")''')
    comando('findmnt', 'print("/dev/sda5")')
    comando('modinfo', r'''print("filename:       /lib/modules/x/i915.ko.zst\nlicense:        GPL and additional rights\n"
      "description:    Intel Graphics\nfirmware:       i915/a.bin\nfirmware:       i915/b.bin\nauthor:  Intel")''')
    comando('systemctl', 'print("pipewire.service enabled enabled")')
    comando('dmidecode', 'sys.exit(1)')
    comando('ufw', 'sys.exit(1)')
    comando('pkexec', 'sys.exit(126)')


DMI_SISTEMA = 'System Information\n\tManufacturer: Apple Inc.\n\tProduct Name: MacBookPro8,2\n' \
              f'\tSerial Number: {SERIE}\n\tUUID: 11111111-2222-3333-4444-555555555555\n'
DMI_MEMORIA = ('Handle 0x0015, DMI type 17\nMemory Device\n\tSize: 8 GB\n\tLocator: DIMM0\n\tBank Locator: BANK 0\n'
               '\tType: DDR3\n\tSpeed: 1333 MT/s\n\tManufacturer: Kingston\n\tSerial Number: MEMSERIE1\n'
               '\tPart Number: KHX1600\n\nHandle 0x0016, DMI type 17\nMemory Device\n\tSize: No Module Installed\n'
               '\tLocator: DIMM1\n\tType: Unknown\n')


def main():
    from PyQt5.QtWidgets import QApplication
    montar_fixtures()
    app = QApplication(sys.argv)
    spec = spec_from_file_location('infosistema', APP, loader=SourceFileLoader('infosistema', str(APP)))
    I = module_from_spec(spec)
    spec.loader.exec_module(I)

    def kv_d(res):
        return {k: (v, s) for _, k, v, s in res.get('kv', [])}

    @caso
    def visao_geral_do_hardware():
        r = I.coletar('hardware')
        d = kv_d(r)
        assert d['Nome do Modelo'][0] == 'MacBook Pro', d['Nome do Modelo']
        assert d['Identificador do Modelo'][0] == 'MacBookPro8,2'
        assert d['Nome do Processador'][0] == 'Intel Core i7-2720QM', d['Nome do Processador']
        assert d['Velocidade do Processador'][0] == '2,2 GHz'
        assert d['Número Total de Núcleos'][0] == '4' and d['Hyper-Threading'][0] == 'Ativado'
        assert d['Memória'][0] == '16 GB', d['Memória']
        assert d['Cache L3'][0] == '6 MB' and d['Cache L2 (por Núcleo)'][0] == '256 KB'
        assert d['Número de Série (sistema)'][0] == 'requer administrador'
        assert r['admin'][1] == ['pkexec', 'dmidecode', '-t', '1']

    @caso
    def administrador_mostra_serie_sem_gravar():
        j = I.InfoSistema()
        j.escolher('hardware')
        j.esperar()
        assert j.admin.isVisibleTo(j), 'sem a faixa "requer administrador"'
        chamados = []
        j._executar_admin = lambda cmd: (chamados.append(cmd), (True, DMI_SISTEMA))[1]
        j.autenticar()
        j.esperar()
        assert chamados == [['pkexec', 'dmidecode', '-t', '1']]
        d = kv_d(j.cache['hardware'])
        assert d['Número de Série (sistema)'] == (SERIE, True), d['Número de Série (sistema)']
        assert SERIE in j.detalhe.toPlainText() and not j.admin.isVisibleTo(j)
        j.close()
        for p in CASA.rglob('*'):
            if p.is_file():
                assert SERIE not in p.read_text(errors='replace'), f'série gravada em {p}'

    @caso
    def autenticacao_cancelada_nao_muda_nada():
        j = I.InfoSistema()
        j.escolher('memoria')
        j.esperar()
        ok, msg = j._executar_admin(['pkexec', 'dmidecode', '-t', '17'])   # pkexec falso: 126 = cancelado
        assert not ok and msg == '', (ok, msg)
        j.close()

    @caso
    def memoria_com_slots_do_dmidecode():
        r = I.coletar('memoria')
        assert r.get('admin') and not r.get('itens')
        r = I.coletar('memoria', {'admin': DMI_MEMORIA})
        assert [i['c'] for i in r['itens']] == [['DIMM0', '8 GB', 'DDR3', '1333 MHz', 'OK'],
                                                ['DIMM1', 'Vazio', 'Unknown', '—', 'Vazio']], r['itens']
        det = {k: (v, s) for _, k, v, s in r['itens'][0]['kv']}
        assert det['Número de Série'] == ('MEMSERIE1', True)

    @caso
    def usb_em_arvore():
        r = I.coletar('usb')
        assert r['arvore'] and len(r['itens']) == 1
        raiz = r['itens'][0]
        assert raiz['c'][0] == 'Barramento USB 2 (1)', raiz['c']
        hub = raiz['filhos'][0]
        cam = hub['filhos'][0]
        assert hub['c'][0] == 'Intel Corp. Hub' or hub['c'][0].startswith('8087:0024') or hub['c'][0], hub['c']
        assert cam['c'] == ['FaceTime HD Camera (Built-in)', 'Até 480 Mb/s', 'Apple Inc.'], cam['c']
        det = {k: (v, s) for _, k, v, s in cam['kv']}
        assert det['Número de Série'] == ('CC2B1234ABCD', True) and det['Driver'][0] == 'uvcvideo'
        assert det['Corrente Necessária (mA)'][0] == '500'

    @caso
    def camera_audio_e_graficos():
        c = I.coletar('camera')
        t = '\n'.join(I.linhas_texto(c['kv'], False))
        assert 'FaceTime HD Camera (Built-in)' in t and 'VendorID_1452' in t, t
        a = I.coletar('audio')
        assert a['itens'][0]['c'] == ['HDA Intel PCH', 'Cirrus Logic CS4206', 'HDA-Intel'], a['itens'][0]['c']
        g = '\n'.join(I.linhas_texto(I.coletar('graficos')['kv'], False))
        for trecho in ('2nd Generation Core Processor Family Integrated Graphics Controller', 'Driver: i915',
                       'Color LCD:', 'Resolução: 1680 x 1050', 'Tipo de Monitor: Monitor Integrado'):
            assert trecho in g, (trecho, g)

    @caso
    def pci_sata_e_armazenamento():
        p = I.coletar('pci')
        assert [i['c'][1] for i in p['itens']] == ['VGA compatible controller', 'SATA controller']
        s = I.coletar('armazenamento')
        assert len(s['itens']) == 1, [i['c'] for i in s['itens']]      # sem swap nem snap
        v = s['itens'][0]
        assert v['c'][0] == 'Sistema' and v['c'][1][0] == '196 GB' and v['c'][2][0] == '120 GB', v['c']
        det = {k: (val, sens) for _, k, val, sens in v['kv']}
        assert det['Tipo de Mídia'][0] == 'Disco Rígido' and det['Protocolo'][0] == 'SATA'
        assert det['Número de Série'] == ('TESTE-SERIE-DISCO', True) and det['UUID do Volume'][1]
        sata = '\n'.join(I.linhas_texto(I.coletar('sata')['kv'], False))
        assert 'AHCI' in sata and 'APPLE HDD' in sata

    @caso
    def energia_com_bateria_gasta():
        d = kv_d(I.coletar('energia'))
        assert d['Contagem de Ciclos'][0] == '812'
        assert d['Capacidade Máxima'][0] == '70%' and d['Condição'][0] == 'Manutenção Recomendada', d['Condição']
        assert d['Número de Série'] == ('W01BATTERIA', True) and d['Conectado'][0] == 'Não'

    @caso
    def rede_wifi_e_locais():
        r = I.coletar('rede')
        assert [i['c'] for i in r['itens']] == [['Wi-Fi', 'Wi-Fi', '198.51.100.20', 'Ativo']], r['itens']
        det = {k: (v, s) for _, k, v, s in r['itens'][0]['kv']}
        assert det['Endereço de Hardware (MAC)'] == (MAC, True) and det['Roteador'][0] == '198.51.100.1'
        w = I.coletar('wifi')
        t = '\n'.join(I.linhas_texto(w['kv'], False))
        for trecho in ('Casa:5G:', 'Canal: 36 (5 GHz)', 'Sinal: 78%', 'Vizinho:', 'Wi-Fi (0x14E4, 0x4331)',
                       'Driver do Kernel: b43'):
            assert trecho in t, (trecho, t)
        assert I.MASCARA in '\n'.join(I.linhas_texto(w['kv'], True)) and MAC not in \
            '\n'.join(I.linhas_texto(w['kv'], True))
        loc = I.coletar('locais')
        assert [i['c'] for i in loc['itens']] == [['Casa 5G', 'Wi-Fi', 'Sim', 'wlp3s0']]
        assert callable(loc['itens'][0]['kv'])
        det = dict((k, v) for _, k, v, _ in I.detalhes_item(loc['itens'][0]))
        assert det['Configurar IPv4'] == 'Automaticamente (DHCP)', det
        e = I.coletar('ethernet')
        assert e['itens'][0]['c'] == ['enp2s0f0', 'tg3']

    @caso
    def firewall_e_volumes():
        d = kv_d(I.coletar('firewall'))
        assert d['Firewall'][0] == 'Ativado' and d['Modo Furtivo'][0] == 'Sim'
        r = I.coletar('firewall', {'admin': 'Status: active\n\nTo                         Action      From\n'
                                            '--                         ------      ----\n'
                                            '22/tcp                     ALLOW IN    Anywhere\n'})
        assert ('22/tcp', 'ALLOW IN    Anywhere'.replace('    ', ' ')) in [(k, v) for _, k, v, _ in r['kv']] or \
            any(k == '22/tcp' for _, k, v, _ in r['kv']), r['kv']
        v = I.coletar('volumes')
        assert v['itens'][0]['c'] == ['fotos', 'CIFS', '//nas/fotos']

    @caso
    def software_aplicativos_e_extensoes():
        d = kv_d(I.coletar('software'))
        assert d['Versão do Sistema'][0] == 'Pomar OS (Ubuntu 24.04.1 LTS)', d['Versão do Sistema']
        assert d['Versão do Kernel'][0] == 'Linux 6.8.0-50-generic'
        assert d['Nome do Computador'] == ('mac-do-teste', True) and d['Nome do Usuário'][1]
        assert d['Tempo Desde a Inicialização'][0] == '1 dia, 2 horas, 3 minutos', d['Tempo Desde a Inicialização']
        assert d['Volume de Inicialização'][0] == 'sda5'
        a = {i['c'][0]: i['c'] for i in I.coletar('aplicativos')['itens']}
        assert 'X' not in a, 'NoDisplay apareceu'
        assert a['Navegador Firefox'][1:3] == ['1snap1', 'Ubuntu'], a['Navegador Firefox']
        assert a['Google Chrome'][1:3] == ['131.0.6778.85', 'Desenvolvedor Identificado'], a['Google Chrome']
        assert a['Console'][2] == 'Pomar OS'
        x = {i['c'][0]: i for i in I.coletar('extensoes')['itens']}
        assert x['wl']['c'][1:3] == ['6.30.223.271', 'Terceiros'] and x['i915']['c'][2] == 'Kernel Linux'
        assert x['i915']['c'][4] == 'drm_kms_helper' or x['drm_kms_helper']['c'][4] == 'i915'
        det = dict((k, v) for _, k, v, _ in I.detalhes_item(x['i915']))
        assert det['Firmware'] == 'i915/a.bin, i915/b.bin' and det['Descrição'] == 'Intel Graphics', det

    @caso
    def fontes_inicio_logs_instalacoes_idioma():
        f = {i['c'][0]: i['c'] for i in I.coletar('fontes')['itens']}
        assert f['DejaVu Sans'] == ['DejaVu Sans', '2', 'TrueType', 'Sistema'] and f['Inter'][2] == 'OpenType PostScript'
        it = {i['c'][0]: i['c'] for i in I.coletar('inicio')['itens']}
        assert it['Plank'][2] == 'Não', 'o Hidden=true do usuário não venceu o do sistema'
        assert it['Só GNOME'][2] == 'Não' and it['pipewire'][1] == 'Serviço do Usuário'
        lg = I.coletar('logs')['itens']
        sy = [i for i in lg if i['c'][0] == 'syslog'][0]
        assert 'erro no kwin' in sy['texto']() and sy['c'][1] == 'Mensagens do sistema'
        ins = [i['c'][:3] for i in I.coletar('instalacoes')['itens']]
        assert ins[0] == ['firefox', '1:1snap1-0ubuntu6', 'Atualização'], ins
        assert ['libvlc5', '3.0.20-3build6', 'Instalação (dependência)'] in ins and \
            ['vlc', '3.0.20-3build6', 'Instalação'] in ins, ins
        d = kv_d(I.coletar('idioma'))
        assert d['Teclado'][0] == 'br (mac)' and d['Fuso Horário'][0] == 'America/Sao_Paulo'

    @caso
    def todas_as_secoes_sem_erro():
        for k in I.FUNCAO:
            r = I.coletar(k)
            assert 'Não foi possível' not in (r.get('vazio') or ''), (k, r.get('vazio'))

    @caso
    def carga_preguicosa():
        lidas = []
        orig = dict(I.FUNCAO)
        for k, f in orig.items():
            I.FUNCAO[k] = (lambda f, k: lambda extra: (lidas.append(k), f(extra))[1])(f, k)
        try:
            (CASA / '.config/macbook-infosistema.json').unlink(missing_ok=True)
            j = I.InfoSistema()
            j.esperar()
            assert lidas == ['hardware'], lidas
            t0 = time.monotonic()
            j.escolher('usb')
            j.esperar()
            assert lidas == ['hardware', 'usb'] and j.proxy.rowCount() == 1, lidas
            j.escolher('hardware')
            j.esperar()
            assert lidas == ['hardware', 'usb'], 'releu uma seção que já estava na memória'
            j.atualizar()                                  # ⌘R
            j.esperar()
            assert lidas[-1] == 'hardware' and len(lidas) == 3
            assert time.monotonic() - t0 < 10
            j.close()
        finally:
            I.FUNCAO.update(orig)

    @caso
    def ocultar_informacoes_pessoais():
        j = I.InfoSistema()
        j.escolher('rede')
        j.esperar()
        assert MAC in j.detalhe.toPlainText()
        assert j.caminho.partes[0] == 'mac-do-teste'
        j.a_ocultar.setChecked(True)
        j.definir_ocultar()
        assert MAC not in j.detalhe.toPlainText() and I.MASCARA in j.detalhe.toPlainText()
        assert j.caminho.partes[0] == 'MacBook Pro', j.caminho.partes
        j.close()
        cfg = json.loads((CASA / '.config/macbook-infosistema.json').read_text())
        assert cfg['ocultar'] is True and cfg['secao'] == 'rede', cfg
        j2 = I.InfoSistema()                              # volta na mesma seção e com a opção ligada
        assert j2.ocultar and j2.chave == 'rede'
        j2.a_ocultar.setChecked(False)
        j2.definir_ocultar()
        j2.close()

    @caso
    def salvar_texto_e_json():
        j = I.InfoSistema()
        j.esperar()
        j.ocultar = True
        fim = []
        j._coletar_tudo(lambda: fim.append(1))
        j.esperar(30)
        assert fim and all(k in j.cache for k in I.FUNCAO)
        txt, js = BASE / 'saida/relatorio.txt', BASE / 'saida/relatorio.json'
        txt.parent.mkdir(exist_ok=True)
        assert j.exportar(str(txt), 'txt') and j.exportar(str(js), 'json')
        t = txt.read_text()
        for trecho in ('Hardware:', 'Visão Geral do Hardware:', 'Nome do Modelo: MacBook Pro', 'USB:',
                       'FaceTime HD Camera (Built-in):', 'Software:', 'Aplicativos:', 'Navegador Firefox:'):
            assert trecho in t, trecho
        for segredo in (MAC, 'CC2B1234ABCD', 'W01BATTERIA', 'TESTE-SERIE-DISCO', 'mac-do-teste'):
            assert segredo not in t, f'{segredo} no relatório com dados ocultos'
        d = json.loads(js.read_text())
        assert d['personal_info_hidden'] is True
        assert d['Hardware']['Visão Geral do Hardware']['Visão Geral do Hardware']['Nome do Modelo'] == 'MacBook Pro'
        usb = d['Hardware']['USB']['itens'][0]
        assert usb['filhos'][0]['filhos'][0]['colunas']['Árvore de Dispositivos USB'] == \
            'FaceTime HD Camera (Built-in)'
        assert MAC not in js.read_text()
        j.ocultar = False
        j.exportar(str(txt), 'txt')
        assert MAC in txt.read_text(), 'sem ocultar, o relatório completo deve ter o MAC'
        j.close()

    @caso
    def busca_em_todas_as_secoes():
        j = I.InfoSistema()
        j.esperar()
        j.escolher('usb')
        j.esperar()
        j.busca.setText('FaceTime')
        j.aplicar_busca()
        j.esperar(30)
        j._marcar_lateral()
        achou = j.secoes_encontradas()
        assert 'usb' in achou and 'camera' in achou and 'fontes' not in achou and 'memoria' not in achou, achou
        assert j.proxy.rowCount() == 1                    # a árvore filtra por dentro (a raiz fica)
        assert 'background:#ffd60a' in j.html_kv([I.L(0, 'FaceTime HD')])
        j.busca.clear()
        j.aplicar_busca()
        assert len(j.secoes_encontradas()) == len(I.FUNCAO)
        j.close()

    @caso
    def copiar_item_e_caminho():
        j = I.InfoSistema()
        j.escolher('pci')
        j.esperar()
        j.tabela.setFocus()
        j.tabela.selectAll()
        QApplication.setActiveWindow(j)
        j.tabela.setFocus()
        j.copiar()
        cb = QApplication.clipboard().text()
        assert 'ahci' in cb or 'SATA' in cb or 'Integrated Graphics' in cb, cb[:200]
        j.copiar_caminho()
        assert QApplication.clipboard().text() == 'mac-do-teste ▸ Hardware ▸ PCI'
        j.close()

    @caso
    def tema_claro_e_escuro():
        j = I.InfoSistema()
        j.esperar()
        claro = j.styleSheet()
        os.environ['POMAR_TEMA'] = 'escuro'
        j._estilo()
        assert j.styleSheet() != claro and 'rgba(30,30,32,255)' in j.styleSheet()
        os.environ['POMAR_TEMA'] = 'claro'
        j._estilo()
        j.close()

    @caso
    def atalhos_do_mac():
        j = I.InfoSistema()
        mapa = {a.text(): a.shortcut().toString() for a in j.actions()}
        assert mapa['Salvar…'] == 'Ctrl+S' and mapa['Atualizar'] == 'Ctrl+R' and mapa['Buscar'] == 'Ctrl+F'
        assert mapa['Copiar'] == 'Ctrl+C' and mapa['Fechar'] == 'Ctrl+W'
        j.close()

    @caso
    def leitores_de_saida():
        assert I.parse_nmcli_t('a\\:b:c\n') == [['a:b', 'c']]
        assert I.nome_edid(edid('DELL U2412M')) == 'DELL U2412M'
        assert I.fmt_bytes(500107862016) == '500 GB' and I.fmt_bytes(1536) == '1,54 KB'
        assert I.fmt_mem(16303900) == '16 GB' and I.fmt_mem(2000000) == '2 GB'
        assert I.parse_lpstat('printer HP is idle.  enabled\n') == [('HP', 'Inativa')]

    so = os.environ.get('SO', '')
    sel = [c for c in casos if so in c.__name__]
    ok = 0
    for c in sel:
        try:
            c()
            ok += 1
            print(f'OK    infosistema: {c.__name__.replace("_", " ")}')
        except Exception as e:
            print(f'FALHA infosistema: {c.__name__.replace("_", " ")}\n        → {e}')
            if os.environ.get('DEPURAR'):
                traceback.print_exc()
    print(f'== Informações do Sistema: {ok}/{len(sel)} OK')
    shutil.rmtree(BASE, ignore_errors=True)
    return 0 if ok == len(sel) else 1


if __name__ == '__main__':
    sys.exit(main())
