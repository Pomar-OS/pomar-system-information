#!/usr/bin/env python3
"""Informações do Sistema: o relatório de hardware, rede e software, no estilo do app do macOS.

- À esquerda, a árvore Hardware / Rede / Software (clicar no grupo mostra a visão geral dele); à direita, a tabela
  de itens da seção (USB em árvore, PCI, Aplicativos…) e embaixo os detalhes chave: valor do item escolhido.
- Dados de /sys, /proc, lspci, lsblk, nmcli, fc-list, dpkg-query… sem root. O que exige root (módulos de memória,
  regras do firewall, número de série) mostra "requer administrador" com o botão Autenticar… (pkexec, nada gravado).
- Cada seção só é lida quando aberta, numa thread (início rápido em máquina antiga); ⌘R relê tudo.
- Arquivo ▸ Salvar… (.txt ou .json), Editar ▸ Copiar, ⌘F busca em todas as seções.
- Privacidade: números de série, endereços MAC, UUIDs, nome do computador e do usuário só aparecem na tela e podem
  ser ocultados (Visualizar ▸ Ocultar Informações Pessoais, que vale também para o relatório salvo). Nada vai a log.
Testes: INFOSIS_RAIZ=pasta prefixa /sys, /proc, /etc, /var e /run (fixtures); comandos falsos pelo PATH.
"""
import glob
import gzip
import json
import os
import platform
import pwd
import re
import shutil
import subprocess
import sys
import time

from PyQt5.QtCore import QEvent, QPointF, QRectF, QSize, QSortFilterProxyModel, QThread, QTimer, Qt, pyqtSignal
from PyQt5.QtGui import (QColor, QFont, QFontMetrics, QIcon, QKeySequence, QPainter, QPainterPath, QPalette, QPen,
                         QPixmap, QStandardItem, QStandardItemModel)
from PyQt5.QtWidgets import (QAbstractItemView, QAction, QApplication, QFileDialog, QFrame, QHBoxLayout, QHeaderView,
                             QLabel, QLineEdit, QMainWindow, QMessageBox, QPushButton, QSplitter, QStyle,
                             QStyledItemDelegate, QTextBrowser, QTreeView, QVBoxLayout, QWidget)

try:
    import marca                      # comum/marca.py: nomes da marca ativa
except ImportError:
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'comum'))
    try:
        import marca
    except ImportError:               # sem o pacote de marca: nomes do macOS em português
        marca = None

__version__ = '1.0.0'
AZUL = QColor(10, 132, 255)
SERVIDOR = f'macbook-infosistema-{os.getuid()}'
MASCARA = '••••••••'
SEM_INFO = 'Nenhuma informação encontrada.'


def nome_marca(chave, padrao):
    return marca.nome(chave, padrao) if marca else padrao


def titulo_app():
    return nome_marca('infosistema', 'Informações do Sistema')


# ================================================================ acesso ao sistema (trocável nos testes)
def raiz():
    return os.environ.get('INFOSIS_RAIZ', '')


def cam(p):
    """Caminho real: nos testes, /sys, /proc, /etc, /var e /run ficam numa pasta de fixtures."""
    r = raiz()
    return r + p if r and p.startswith(('/sys', '/proc', '/etc', '/var', '/run', '/usr/share', '/usr/local/share')) \
        else p


def ler(p, padrao=''):
    try:
        with open(cam(p), encoding='utf-8', errors='replace') as f:
            return f.read().strip()
    except OSError:
        return padrao


def ler_bytes(p):
    try:
        with open(cam(p), 'rb') as f:
            return f.read()
    except OSError:
        return b''


def lista(padrao):
    """glob com o prefixo de testes; devolve os caminhos SEM o prefixo."""
    r = raiz()
    return sorted(x[len(r):] if r and x.startswith(r) else x for x in glob.glob(cam(padrao)))


def existe(p):
    return os.path.exists(cam(p))


def ligacao(p):
    """Nome do destino de um link simbólico (ex.: o driver de um dispositivo)."""
    try:
        return os.path.basename(os.readlink(cam(p)))
    except OSError:
        return ''


def rodar(cmd, tempo=8, parcial=False):
    """Saída do comando, '' se falhar (parcial: a saída mesmo com erro), None se não existir. Sem shell."""
    if not shutil.which(cmd[0]):
        return None
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=tempo, errors='replace',
                           env=dict(os.environ, LC_ALL='C', LANG='C'))
        return r.stdout if r.returncode == 0 or parcial else ''
    except (OSError, subprocess.SubprocessError):
        return ''


# ================================================================ formatação
def fmt_bytes(n, base=1000):
    """Como o Mac (base 1000): 500,11 GB · 16 GB."""
    if n in (None, ''):
        return '—'
    n = float(n)
    for u in ('bytes', 'KB', 'MB', 'GB', 'TB'):
        if abs(n) < base or u == 'TB':
            if u == 'bytes':
                return f'{n:.0f} bytes'
            t = f'{n:.2f}'.rstrip('0').rstrip('.') if n < 100 else f'{n:.0f}'
            return f'{t} {u}'.replace('.', ',')
        n /= base


def fmt_mem(kb):
    """Memória instalada arredondada como no Mac: 16 GB."""
    gb = kb / 1024 / 1024
    for t in (1, 2, 3, 4, 6, 8, 12, 16, 24, 32, 48, 64, 96, 128, 192, 256):
        if gb <= t * 1.02 and gb >= t * 0.85:
            return f'{t} GB'
    return f'{gb:.0f} GB'


def fmt_ghz(khz):
    return f'{khz / 1e6:.1f} GHz'.replace('.', ',')


def fmt_duracao(seg):
    seg = int(seg)
    d, r = divmod(seg, 86400)
    h, r = divmod(r, 3600)
    m = r // 60
    partes = []
    if d:
        partes.append(f'{d} dia' + ('s' if d > 1 else ''))
    if h:
        partes.append(f'{h} hora' + ('s' if h > 1 else ''))
    partes.append(f'{m} minuto' + ('s' if m != 1 else ''))
    return ', '.join(partes)


def fmt_data(ts):
    return time.strftime('%d/%m/%Y, %H:%M', time.localtime(ts)) if ts else '—'


def sim(v):
    return 'Sim' if v else 'Não'


def L(nivel, chave, valor=None, sensivel=False):
    """Uma linha do relatório. valor None = título de grupo ("Chave:" em negrito)."""
    return (nivel, chave, valor, sensivel)


def item(colunas, kv=None, **extra):
    """Item de uma tabela: colunas (texto ou (texto, ordem)), detalhes kv (lista ou função), filhos, texto."""
    d = {'c': list(colunas), 'kv': kv or []}
    d.update(extra)
    return d


def texto_col(v):
    return v[0] if isinstance(v, tuple) else ('' if v is None else str(v))


def mascarar(valor, sensivel, ocultar):
    return MASCARA if (sensivel and ocultar and valor not in (None, '', '—')) else valor


# ================================================================ leitores de saída (testáveis)
def parse_lspci_vmm(texto):
    """Saída do `lspci -vmm -nn -k` → lista de dicts (Slot, Class, Vendor, Device, Rev, Driver…)."""
    devs = []
    for bloco in (texto or '').strip().split('\n\n'):
        d = {}
        for linha in bloco.splitlines():
            k, _, v = linha.partition(':')
            if v:
                d[k.strip()] = v.strip()
        if d.get('Slot'):
            devs.append(d)
    return devs


def sem_id(nome):
    """'Intel Corporation [8086]' → 'Intel Corporation'."""
    return re.sub(r'\s*\[[0-9a-fA-F]{4}\]$', '', nome or '').strip()


def id_de(nome):
    m = re.search(r'\[([0-9a-fA-F]{4})\]$', nome or '')
    return f'0x{m.group(1).lower()}' if m else '—'


def parse_dmidecode_memoria(texto):
    """`dmidecode -t 17` → lista de slots (dict)."""
    slots = []
    for bloco in (texto or '').split('\n\n'):
        if 'Memory Device' not in bloco:
            continue
        d = {}
        for linha in bloco.splitlines():
            k, _, v = linha.strip().partition(':')
            if v:
                d[k.strip()] = v.strip()
        slots.append(d)
    return slots


def parse_dmidecode_sistema(texto):
    d = {}
    for linha in (texto or '').splitlines():
        k, _, v = linha.strip().partition(':')
        if k.strip() in ('Serial Number', 'UUID', 'Product Name', 'Manufacturer') and v.strip():
            d.setdefault(k.strip(), v.strip())
    return d


def parse_nmcli_t(texto):
    """`nmcli -t` separa por ':' e escapa ':' como '\\:' → lista de listas."""
    linhas = []
    for linha in (texto or '').splitlines():
        if not linha:
            continue
        campos, atual, esc = [], '', False
        for ch in linha:
            if esc:
                atual += ch
                esc = False
            elif ch == '\\':
                esc = True
            elif ch == ':':
                campos.append(atual)
                atual = ''
            else:
                atual += ch
        campos.append(atual)
        linhas.append(campos)
    return linhas


def nome_edid(edid):
    """Nome do monitor no EDID (descritor 0xFC), ou ''."""
    if len(edid) < 128:
        return ''
    for i in range(54, 126, 18):
        d = edid[i:i + 18]
        if d[0:3] == b'\x00\x00\x00' and d[3] == 0xFC:
            return d[5:18].split(b'\n')[0].decode('ascii', 'replace').strip()
    return ''


def parse_desktop(texto):
    """[Desktop Entry] de um .desktop → dict (Name com pt_BR/pt preferidos)."""
    d, dentro = {}, False
    for linha in texto.splitlines():
        linha = linha.strip()
        if linha.startswith('['):
            dentro = linha == '[Desktop Entry]'
            continue
        if not dentro or '=' not in linha or linha.startswith('#'):
            continue
        k, _, v = linha.partition('=')
        d[k.strip()] = v.strip()
    for k in ('Name[pt_BR]', 'Name[pt]'):
        if d.get(k):
            d['Name'] = d[k]
            break
    return d


def parse_apt_historico(texto):
    """history.log do apt → lista (data, ação, pacote, versão, automático)."""
    r = []
    for bloco in texto.split('\n\n'):
        data = ''
        for linha in bloco.splitlines():
            k, _, v = linha.partition(': ')
            if k == 'Start-Date':
                data = ' '.join(v.split())
            elif k in ('Install', 'Upgrade', 'Remove', 'Purge', 'Reinstall', 'Downgrade'):
                for m in re.finditer(r'([^\s,()]+) \(([^)]*)\)', v):
                    nome = m.group(1).split(':')[0]
                    partes = [p.strip() for p in m.group(2).split(',')]
                    auto = 'automatic' in partes
                    partes = [p for p in partes if p != 'automatic']
                    ver = partes[-1] if partes else ''
                    r.append((data, k, nome, ver, auto))
    return r


def parse_lpstat(texto):
    """`lpstat -p` → [(nome, estado)]."""
    r = []
    for linha in (texto or '').splitlines():
        m = re.match(r'printer (\S+) (?:is )?(idle|now printing|disabled)?', linha)
        if m:
            est = {'idle': 'Inativa', 'now printing': 'Imprimindo', 'disabled': 'Desativada'}.get(m.group(2), '—')
            r.append((m.group(1), est))
    return r


# ================================================================ seções
def modelo_dmi():
    return ler('/sys/class/dmi/id/product_name')


def sobre_json():
    try:
        with open(os.environ.get('MACBOOK_SOBRE_JSON', '/usr/local/share/macbook/sobre.json')) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def nome_modelo():
    """'MacBook Pro' (do pacote de marca, modelo.<DMI>) ou o que o DMI diz."""
    dmi = modelo_dmi()
    m = nome_marca('modelo.' + dmi, '') if dmi else ''
    if m:
        return m.partition('|')[0]
    return sobre_json().get('nome') or dmi or platform.node() or 'Computador'


def info_cpu():
    blocos = [b for b in ler('/proc/cpuinfo').split('\n\n') if b.strip()]
    d = {'modelo': '', 'fisicos': set(), 'nucleos': {}, 'threads': len(blocos), 'flags': ''}
    for b in blocos:
        campos = {}
        for linha in b.splitlines():
            k, _, v = linha.partition(':')
            campos[k.strip()] = v.strip()
        d['modelo'] = d['modelo'] or campos.get('model name', '')
        d['flags'] = d['flags'] or campos.get('flags', '')
        f = campos.get('physical id', '0')
        d['fisicos'].add(f)
        d['nucleos'][f] = int(campos.get('cpu cores', 1) or 1)
    d['n_nucleos'] = sum(d['nucleos'].values()) or d['threads']
    mx = ler('/sys/devices/system/cpu/cpu0/cpufreq/cpuinfo_max_freq')
    m = re.search(r'@\s*([\d.]+)GHz', d['modelo'])
    d['ghz'] = fmt_ghz(float(m.group(1)) * 1e6) if m else (fmt_ghz(int(mx)) if mx.isdigit() else '—')
    nome = re.sub(r'\((R|TM|r|tm)\)', '', d['modelo'])
    nome = re.sub(r'\s+CPU\b|\s*@.*$|\s+Processor\b', '', nome)
    d['nome'] = ' '.join(nome.split()) or platform.processor() or '—'
    return d


def caches():
    r = {}
    for p in lista('/sys/devices/system/cpu/cpu0/cache/index*'):
        nivel, tipo, tam = ler(p + '/level'), ler(p + '/type'), ler(p + '/size')
        if nivel and tipo != 'Instruction':
            if tam.endswith('K') and tam[:-1].isdigit() and int(tam[:-1]) >= 1024:
                tam = f'{int(tam[:-1]) // 1024}M'
            r['L' + nivel] = tam.replace('K', ' KB').replace('M', ' MB')
    return r


def mem_total_kb():
    for linha in ler('/proc/meminfo').splitlines():
        if linha.startswith('MemTotal:'):
            return int(linha.split()[1])
    return 0


def sec_hardware(extra):
    cpu, cc = info_cpu(), caches()
    s = sobre_json()
    dmi = parse_dmidecode_sistema(extra.get('admin', ''))
    serie = s.get('serie') if s.get('serie') not in (None, '', '—') else (
        ler('/sys/class/dmi/id/product_serial') or dmi.get('Serial Number'))
    uuid = ler('/sys/class/dmi/id/product_uuid') or dmi.get('UUID')
    kv = [L(0, 'Visão Geral do Hardware'),
          L(1, 'Nome do Modelo', nome_modelo()),
          L(1, 'Identificador do Modelo', modelo_dmi() or '—'),
          L(1, 'Nome do Processador', cpu['nome']),
          L(1, 'Velocidade do Processador', cpu['ghz']),
          L(1, 'Número de Processadores', str(len(cpu['fisicos']) or 1)),
          L(1, 'Número Total de Núcleos', str(cpu['n_nucleos']))]
    if 'L2' in cc:
        kv.append(L(1, 'Cache L2 (por Núcleo)', cc['L2']))
    if 'L3' in cc:
        kv.append(L(1, 'Cache L3', cc['L3']))
    kv += [L(1, 'Hyper-Threading', 'Ativado' if cpu['threads'] > cpu['n_nucleos'] else 'Desativado'),
           L(1, 'Memória', fmt_mem(mem_total_kb())),
           L(1, 'Versão do Firmware do Sistema', ler('/sys/class/dmi/id/bios_version') or '—'),
           L(1, 'Data do Firmware', ler('/sys/class/dmi/id/bios_date') or '—'),
           L(1, 'Fabricante', ler('/sys/class/dmi/id/sys_vendor') or '—'),
           L(1, 'Número de Série (sistema)', serie or 'requer administrador', bool(serie)),
           L(1, 'UUID de Hardware', uuid or 'requer administrador', bool(uuid))]
    r = {'kv': kv}
    if not (serie and uuid) and shutil.which('dmidecode'):
        r['admin'] = ('O número de série e o UUID requerem administrador.', ['pkexec', 'dmidecode', '-t', '1'])
    return r


def sec_audio(extra):
    itens = []
    cartoes = ler('/proc/asound/cards')
    for m in re.finditer(r'^\s*(\d+)\s+\[([^\]]+)\]:\s*(.+?)\s+-\s+(.+)$', cartoes, re.M):
        n, curto, driver, nome = m.groups()
        codec = ''
        for c in lista(f'/proc/asound/card{n}/codec#*'):
            mc = re.search(r'^Codec:\s*(.+)$', ler(c), re.M)
            if mc:
                codec = mc.group(1)
                break
        kv = [L(0, nome.strip()), L(1, 'Driver', driver.strip()), L(1, 'Identificador', curto.strip())]
        if codec:
            kv.append(L(1, 'Codec', codec))
        disp = []
        for linha in ler('/proc/asound/pcm').splitlines():
            if linha.startswith(f'{int(n):02d}-'):
                partes = [p.strip() for p in linha.split(':')]
                tipos = [('Saída' if 'playback' in p else 'Entrada') for p in partes[3:]]
                disp.append((partes[1], ', '.join(tipos)))
        if disp:
            kv.append(L(1, 'Dispositivos'))
            for nome_d, tipos in disp:
                kv.append(L(2, nome_d, tipos))
        itens.append(item([nome.strip(), codec or '—', driver.strip()], kv))
    if not itens:
        return {'vazio': SEM_INFO}
    return {'colunas': ['Dispositivo', 'Codec', 'Driver'], 'itens': itens}


def dispositivo_usb_de(p):
    """Sobe do dispositivo (classe) até o nó USB (com idVendor), ou ''."""
    try:
        real = os.path.realpath(cam(p))
    except OSError:
        return ''
    while real and real != '/':
        if os.path.exists(os.path.join(real, 'idVendor')):
            return real[len(raiz()):] if raiz() else real
        real = os.path.dirname(real)
    return ''


def sec_bluetooth(extra):
    hcis = lista('/sys/class/bluetooth/hci*')
    hcis = [h for h in hcis if re.match(r'hci\d+$', os.path.basename(h))]
    if not hcis:
        return {'vazio': 'Nenhum controlador Bluetooth encontrado.'}
    kv = []
    show = rodar(['bluetoothctl', 'show'], 3) if shutil.which('bluetoothctl') else None
    info = {}
    for linha in (show or '').splitlines():
        m = re.match(r'Controller ([0-9A-F:]{17})', linha.strip())
        if m:
            info['Endereço'] = m.group(1)
        k, _, v = linha.strip().partition(': ')
        if k in ('Name', 'Powered', 'Discoverable', 'Pairable', 'Alias') and v:
            info[k] = v
    for h in hcis:
        usb = dispositivo_usb_de(h + '/device')
        kv.append(L(0, 'Controlador Bluetooth'))
        if usb:
            kv += [L(1, 'Fabricante', ler(usb + '/manufacturer') or '—'),
                   L(1, 'Produto', ler(usb + '/product') or '—'),
                   L(1, 'ID do Fabricante', '0x' + ler(usb + '/idVendor')),
                   L(1, 'ID do Produto', '0x' + ler(usb + '/idProduct'))]
        kv.append(L(1, 'Interface', os.path.basename(h)))
        drv = ligacao(h + '/device/driver')
        if drv:
            kv.append(L(1, 'Driver', drv))
        if info.get('Endereço'):
            kv.append(L(1, 'Endereço', info['Endereço'], True))
        if 'Powered' in info:
            kv.append(L(1, 'Estado', 'Ativado' if info['Powered'] == 'yes' else 'Desativado'))
        if 'Discoverable' in info:
            kv.append(L(1, 'Detectável', sim(info['Discoverable'] == 'yes')))
    return {'kv': kv}


def sec_camera(extra):
    itens = []
    for v in lista('/sys/class/video4linux/video*'):
        nome = ler(v + '/name') or os.path.basename(v)
        if ler(v + '/index', '0') not in ('0', ''):
            continue                                   # cada câmera tem nós de metadados (index 1)
        usb = dispositivo_usb_de(v + '/device')
        kv = [L(0, nome)]
        if usb:
            kv += [L(1, 'ID do Modelo', f'UVC Camera VendorID_{int(ler(usb + "/idVendor") or "0", 16)} '
                                        f'ProductID_{int(ler(usb + "/idProduct") or "0", 16)}'),
                   L(1, 'Fabricante', ler(usb + '/manufacturer') or '—'),
                   L(1, 'ID Único', ler(usb + '/serial') or '—', True)]
        kv.append(L(1, 'Dispositivo', '/dev/' + os.path.basename(v)))
        itens.append(item([nome], kv))
    if not itens:
        return {'vazio': 'Nenhuma câmera encontrada.'}
    return {'kv': [l for i in itens for l in i['kv']]}


def usb_dispositivos():
    r = []
    for p in lista('/sys/bus/usb/devices/*'):
        b = os.path.basename(p)
        if ':' in b or not existe(p + '/idVendor'):
            continue
        r.append({'no': b, 'caminho': p, 'vendor': ler(p + '/idVendor'), 'produto_id': ler(p + '/idProduct'),
                  'produto': ler(p + '/product'), 'fabricante': ler(p + '/manufacturer'),
                  'velocidade': ler(p + '/speed'), 'serie': ler(p + '/serial'), 'versao': ler(p + '/version'),
                  'energia': ler(p + '/bMaxPower'), 'bus': ler(p + '/busnum'), 'dev': ler(p + '/devnum'),
                  'drivers': sorted({ligacao(i + '/driver') for i in lista(p + f'/{b}:*') if ligacao(i + '/driver')})})
    return r


def nomes_lsusb():
    """'8087:0024' → 'Intel Corp. Integrated Rate Matching Hub', do lsusb (quando o dispositivo não diz)."""
    d = {}
    for linha in (rodar(['lsusb'], 4) or '').splitlines():
        m = re.match(r'Bus \d+ Device \d+: ID ([0-9a-f]{4}:[0-9a-f]{4}) (.*)$', linha)
        if m:
            d[m.group(1)] = m.group(2).strip()
    return d


def fmt_velocidade_usb(v):
    return {'1.5': 'Até 1,5 Mb/s', '12': 'Até 12 Mb/s', '480': 'Até 480 Mb/s', '5000': 'Até 5 Gb/s',
            '10000': 'Até 10 Gb/s', '20000': 'Até 20 Gb/s'}.get(v, f'{v} Mb/s' if v else '—')


def sec_usb(extra):
    devs = usb_dispositivos()
    if not devs:
        return {'vazio': SEM_INFO}
    nomes = nomes_lsusb() if any(not d['produto'] for d in devs) else {}
    nos = {}
    raizes = []
    for d in sorted(devs, key=lambda d: (int(d['bus'] or 0), not d['no'].startswith('usb'), d['no'])):
        vid = f"{d['vendor']}:{d['produto_id']}"
        raiz_bus = d['no'].startswith('usb')
        nome = d['produto'] or nomes.get(vid) or vid
        if raiz_bus:
            v = d['versao'].strip()
            nome = f"Barramento USB {v.split('.')[0] if v else ''}".strip() + f" ({d['bus']})"
        kv = [L(0, nome),
              L(1, 'ID do Produto', '0x' + d['produto_id']), L(1, 'ID do Fabricante', '0x' + d['vendor'] +
                                                               (f" ({d['fabricante']})" if d['fabricante'] else '')),
              L(1, 'Versão', d['versao'] or '—'), L(1, 'Velocidade', fmt_velocidade_usb(d['velocidade']))]
        if d['serie'] and not raiz_bus:
            kv.append(L(1, 'Número de Série', d['serie'], True))
        kv += [L(1, 'ID de Localização', f"{d['no']} (barramento {d['bus']}, dispositivo {d['dev']})")]
        if d['energia']:
            kv.append(L(1, 'Corrente Necessária (mA)', d['energia'].replace('mA', '')))
        if d['drivers']:
            kv.append(L(1, 'Driver', ', '.join(d['drivers'])))
        fab = 'Linux Foundation' if raiz_bus else (d['fabricante'] or '—')
        it = item([nome, fmt_velocidade_usb(d['velocidade']), fab], kv, filhos=[])
        nos[d['no']] = it
        pai = 'usb' + d['bus'] if '.' not in d['no'] and '-' in d['no'] else d['no'].rpartition('.')[0]
        if raiz_bus or pai not in nos:
            raizes.append(it)
        else:
            nos[pai]['filhos'].append(it)
    return {'colunas': ['Árvore de Dispositivos USB', 'Velocidade', 'Fabricante'], 'itens': raizes, 'arvore': True}


def sec_cartao_sd(extra):
    kv = []
    for p in lista('/sys/bus/mmc/devices/*'):
        kv += [L(0, ler(p + '/name') or os.path.basename(p)), L(1, 'Tipo', ler(p + '/type') or 'SD'),
               L(1, 'Fabricante (ID)', ler(p + '/manfid') or '—'), L(1, 'Número de Série', ler(p + '/serial'), True)]
    for d in usb_dispositivos():
        nome = d['produto'] or ''
        if re.search(r'card ?reader|sd ?card|SDXC|SD/MMC', nome, re.I):
            kv += [L(0, 'Leitor de Cartão SD Integrado'), L(1, 'Nome', nome),
                   L(1, 'ID do Fabricante', '0x' + d['vendor']), L(1, 'ID do Produto', '0x' + d['produto_id']),
                   L(1, 'Revisão', d['versao'] or '—'), L(1, 'Número de Série', d['serie'] or '—', True)]
    for p in lista('/sys/class/mmc_host/*'):
        if not kv:
            kv += [L(0, 'Leitor de Cartão SD'), L(1, 'Controlador', os.path.basename(p)),
                   L(1, 'Driver', ligacao(p + '/device/driver') or '—'), L(1, 'Cartão', 'Nenhum cartão inserido')]
    return {'kv': kv} if kv else {'vazio': 'Nenhum leitor de cartão SD encontrado.'}


def sec_energia(extra):
    kv = []
    bats = [p for p in lista('/sys/class/power_supply/*') if ler(p + '/type') == 'Battery']
    cas = [p for p in lista('/sys/class/power_supply/*') if ler(p + '/type') in ('Mains', 'USB')]
    if not bats:
        kv += [L(0, 'Informações da Bateria'), L(1, 'Bateria Instalada', 'Não')]
    for b in bats:
        def n(k):
            v = ler(f'{b}/{k}')
            return int(v) if v.lstrip('-').isdigit() else None
        cheia, proj = n('energy_full') or n('charge_full'), n('energy_full_design') or n('charge_full_design')
        agora = n('energy_now') or n('charge_now')
        un = 'mWh' if n('energy_full') else 'mAh'
        saude = round(100 * cheia / proj) if cheia and proj else None
        kv += [L(0, 'Informações da Bateria'), L(1, 'Informações do Modelo'),
               L(2, 'Número de Série', ler(b + '/serial_number') or '—', True),
               L(2, 'Fabricante', ler(b + '/manufacturer') or '—'),
               L(2, 'Nome do Dispositivo', ler(b + '/model_name') or '—'),
               L(2, 'Tecnologia', ler(b + '/technology') or '—'),
               L(1, 'Informações de Carga'),
               L(2, f'Carga Restante ({un})', str(agora // 1000) if agora else '—'),
               L(2, 'Totalmente Carregada', sim(ler(b + '/status') == 'Full')),
               L(2, 'Carregando', sim(ler(b + '/status') == 'Charging')),
               L(2, f'Capacidade de Carga Total ({un})', str(cheia // 1000) if cheia else '—'),
               L(2, 'Nível de Carga (%)', ler(b + '/capacity') or '—'),
               L(1, 'Informações de Saúde'),
               L(2, 'Contagem de Ciclos', ler(b + '/cycle_count') or '—'),
               L(2, 'Condição', '—' if saude is None else ('Normal' if saude >= 80 else 'Manutenção Recomendada')),
               L(2, 'Capacidade Máxima', f'{saude}%' if saude is not None else '—')]
    kv.append(L(0, 'Informações do Carregador CA'))
    if cas:
        for c in cas:
            kv.append(L(1, 'Conectado', sim(ler(c + '/online') == '1')))
    else:
        kv.append(L(1, 'Conectado', 'Sim' if not bats else '—'))
    gov = ler('/sys/devices/system/cpu/cpu0/cpufreq/scaling_governor')
    kv.append(L(0, 'Configurações do Sistema de Energia'))
    if gov:
        kv.append(L(1, 'Política da CPU', gov))
    kv.append(L(1, 'Suspender', 'Desativado' if existe('/etc/systemd/sleep.conf.d') else 'Padrão do sistema'))
    return {'kv': kv}


def lsblk():
    out = rodar(['lsblk', '-J', '-b', '-o', 'NAME,PATH,SIZE,TYPE,MOUNTPOINT,FSTYPE,LABEL,MODEL,SERIAL,TRAN,ROTA,RM,'
                 'RO,FSAVAIL,FSSIZE,PARTTYPENAME,UUID,VENDOR,REV'])
    try:
        return json.loads(out or '{}').get('blockdevices', [])
    except ValueError:
        return []


def meio(d):
    if (d.get('tran') or '') == 'nvme' or 'nvme' in (d.get('name') or ''):
        return 'SSD (NVMe)'
    return 'Disco Rígido' if d.get('rota') in (True, '1', 1) else 'SSD'


def sec_armazenamento(extra):
    itens = []

    def percorrer(n, disco):
        for f in n.get('children') or []:
            percorrer(f, disco)
        mp = n.get('mountpoint')
        if not mp or n.get('fstype') in ('squashfs', 'swap') or mp.startswith(('/snap/', '[SWAP]')):
            return
        nome = n.get('label') or ('Sistema' if mp == '/' else os.path.basename(mp) or mp)
        cap, livre = n.get('fssize') or n.get('size'), n.get('fsavail')
        kv = [L(0, nome),
              L(1, 'Disponível', fmt_bytes(livre) + (f' ({int(livre):,} bytes)'.replace(',', '.') if livre else '')),
              L(1, 'Capacidade', fmt_bytes(cap) + (f' ({int(cap):,} bytes)'.replace(',', '.') if cap else '')),
              L(1, 'Ponto de Montagem', mp), L(1, 'Sistema de Arquivos', (n.get('fstype') or '—').upper()),
              L(1, 'Gravável', sim(not n.get('ro'))), L(1, 'Removível', sim(disco.get('rm'))),
              L(1, 'Nome do Dispositivo', n.get('name') or '—'), L(1, 'Tipo de Partição', n.get('parttypename') or '—'),
              L(1, 'UUID do Volume', n.get('uuid') or '—', True),
              L(1, 'Dispositivo Físico'),
              L(2, 'Nome do Dispositivo', disco.get('name') or '—'),
              L(2, 'Nome da Mídia', ' '.join(x for x in ((disco.get('vendor') or '').strip(),
                                                          (disco.get('model') or '').strip()) if x) or '—'),
              L(2, 'Tipo de Mídia', meio(disco)), L(2, 'Protocolo', (disco.get('tran') or '—').upper()),
              L(2, 'Interno', sim(not disco.get('rm') and disco.get('tran') != 'usb')),
              L(2, 'Revisão', (disco.get('rev') or '—').strip()),
              L(2, 'Número de Série', disco.get('serial') or '—', True)]
        itens.append(item([nome, (fmt_bytes(cap), int(cap or 0)), (fmt_bytes(livre), int(livre or 0)),
                           sim(not n.get('ro'))], kv))
    for d in lsblk():
        if d.get('type') in ('disk',) or d.get('type', '').startswith('crypt'):
            percorrer(d, d)
    if not itens:
        return {'vazio': SEM_INFO}
    return {'colunas': ['Nome do Volume', 'Capacidade', 'Disponível', 'Gravável'], 'itens': itens}


def sec_sata(extra):
    kv = []
    for d in lspci():
        if re.search(r'SATA|AHCI', d.get('Class', '') + d.get('Device', ''), re.I):
            kv += [L(0, sem_id(d.get('Device'))), L(1, 'Fabricante', sem_id(d.get('Vendor'))),
                   L(1, 'Driver', d.get('Driver', '—'))]
    for d in lsblk():
        if d.get('tran') == 'sata':
            kv += [L(1, (d.get('model') or d.get('name') or '').strip()),
                   L(2, 'Capacidade', fmt_bytes(d.get('size'))), L(2, 'Modelo', (d.get('model') or '—').strip()),
                   L(2, 'Revisão', (d.get('rev') or '—').strip()), L(2, 'Número de Série', d.get('serial') or '—', True),
                   L(2, 'Tipo de Mídia', meio(d)), L(2, 'Dispositivo', d.get('path') or '—')]
    return {'kv': kv} if kv else {'vazio': SEM_INFO}


def lspci():
    return parse_lspci_vmm(rodar(['lspci', '-vmm', '-nn', '-k']) or '')


def sec_graficos(extra):
    kv = []
    for d in lspci():
        cl = d.get('Class', '')
        if not re.search(r'VGA|3D|Display', cl):
            continue
        fab = sem_id(d.get('Vendor'))
        kv += [L(0, sem_id(d.get('Device'))),
               L(1, 'Tipo de Chipset', sem_id(d.get('Device'))),
               L(1, 'Tipo', 'GPU'), L(1, 'Barramento', 'Integrado' if d.get('Slot', '').startswith('00:02')
                                       else 'PCIe'),
               L(1, 'Fabricante', f"{fab} ({id_de(d.get('Vendor'))})"),
               L(1, 'ID do Dispositivo', id_de(d.get('Device'))),
               L(1, 'ID da Revisão', '0x00' + d.get('Rev', '00') if d.get('Rev') else '—'),
               L(1, 'Driver', d.get('Driver', '—'))]
        monitores = []
        for c in lista('/sys/class/drm/card*-*'):
            if ler(c + '/status') != 'connected':
                continue
            con = os.path.basename(c).split('-', 1)[1]
            modos = ler(c + '/modes').splitlines()
            nome = nome_edid(ler_bytes(c + '/edid')) or ('Monitor Integrado' if con.startswith(('eDP', 'LVDS'))
                                                          else con)
            monitores.append((nome, con, modos[0] if modos else ''))
        if monitores:
            kv.append(L(1, 'Monitores'))
            for nome, con, modo in monitores:
                kv += [L(2, nome)]
                if modo:
                    kv.append(L(3, 'Resolução', modo.replace('x', ' x ')))
                kv += [L(3, 'Tipo de Monitor', 'Monitor Integrado' if con.startswith(('eDP', 'LVDS'))
                             else 'Monitor Externo'),
                       L(3, 'Conexão', con), L(3, 'Monitor Principal', sim(monitores[0][1] == con))]
    return {'kv': kv} if kv else {'vazio': SEM_INFO}


def sec_gravacao(extra):
    info = ler('/proc/sys/dev/cdrom/info')
    if 'drive name:' not in info or not info.split('drive name:')[1].strip():
        return {'vazio': 'Nenhum gravador de discos encontrado.'}
    campos = {}
    for linha in info.splitlines():
        k, _, v = linha.partition(':')
        campos[k.strip()] = v.split()
    kv = []
    for i, nome in enumerate(campos.get('drive name', [])):
        def pode(k):
            v = campos.get(k, [])
            return i < len(v) and v[i] == '1'
        modelo = ler(f'/sys/block/{nome}/device/model') or nome
        lidos = [x for x, k in (('CD', 'Can read MCN'), ('DVD', 'Can read DVD')) if pode(k)] or ['CD']
        grava = [x for x, k in (('CD-R', 'Can write CD-R'), ('CD-RW', 'Can write CD-RW'), ('DVD-R', 'Can write DVD-R'),
                                ('DVD-RAM', 'Can write DVD-RAM')) if pode(k)]
        kv += [L(0, modelo), L(1, 'Fabricante', ler(f'/sys/block/{nome}/device/vendor') or '—'),
               L(1, 'Firmware', ler(f'/sys/block/{nome}/device/rev') or '—'),
               L(1, 'Leitura de Discos', ', '.join(lidos)), L(1, 'Gravação de Discos', ', '.join(grava) or 'Não'),
               L(1, 'Dispositivo', '/dev/' + nome)]
    return {'kv': kv}


def sec_memoria(extra):
    total = mem_total_kb()
    kv = [L(0, 'Memória'), L(1, 'Memória Total', fmt_mem(total))]
    meminfo = {l.split(':')[0]: int(l.split()[1]) for l in ler('/proc/meminfo').splitlines() if len(l.split()) >= 2
               and l.split()[1].isdigit()}
    if meminfo.get('SwapTotal'):
        kv.append(L(1, 'Swap', fmt_bytes(meminfo['SwapTotal'] * 1024, 1024)))
    slots = parse_dmidecode_memoria(extra.get('admin', ''))
    r = {'kv': kv}
    if slots:
        itens = []
        for s in slots:
            tam = s.get('Size', '')
            vazio = 'No Module' in tam or not tam
            tam_t = 'Vazio' if vazio else tam.replace(' MB', ' MB').replace(' GB', ' GB')
            k = [L(0, s.get('Locator', 'Slot')), L(1, 'Tamanho', tam_t), L(1, 'Tipo', s.get('Type', '—')),
                 L(1, 'Velocidade', (s.get('Configured Memory Speed') or s.get('Speed') or '—')
                   .replace('MT/s', 'MHz')),
                 L(1, 'Status', 'Vazio' if vazio else 'OK'), L(1, 'Fabricante', s.get('Manufacturer', '—')),
                 L(1, 'Número da Peça', s.get('Part Number', '—')),
                 L(1, 'Número de Série', s.get('Serial Number', '—'), True)]
            itens.append(item([s.get('Locator', '—'), tam_t, s.get('Type', '—'),
                               (s.get('Speed') or '—').replace('MT/s', 'MHz'), 'Vazio' if vazio else 'OK'], k))
        r.update(colunas=['Slot de Memória', 'Tamanho', 'Tipo', 'Velocidade', 'Status'], itens=itens)
        tipos = {s.get('Type') for s in slots if 'No Module' not in s.get('Size', 'No Module')}
        if tipos:
            kv.append(L(1, 'Tipo', ', '.join(sorted(t for t in tipos if t))))
    elif shutil.which('dmidecode'):
        r['admin'] = ('Os módulos de memória (slots, tipo e velocidade) requerem administrador.',
                      ['pkexec', 'dmidecode', '-t', '17'])
    return r


def sec_pci(extra):
    itens = []
    for d in lspci():
        nome = sem_id(d.get('Device'))
        tipo = sem_id(d.get('Class'))
        kv = [L(0, nome), L(1, 'Tipo', tipo), L(1, 'Slot', d.get('Slot', '—')),
              L(1, 'ID do Fabricante', id_de(d.get('Vendor'))), L(1, 'ID do Dispositivo', id_de(d.get('Device'))),
              L(1, 'Fabricante', sem_id(d.get('Vendor'))),
              L(1, 'ID do Subsistema', id_de(d.get('SDevice'))), L(1, 'ID da Revisão', d.get('Rev', '—')),
              L(1, 'Driver Instalado', d.get('Driver', 'Não'))]
        if d.get('Module'):
            kv.append(L(1, 'Módulos', d['Module']))
        itens.append(item([nome, tipo, d.get('Driver', '—'), d.get('Slot', '')], kv))
    if not itens:
        return {'vazio': SEM_INFO}
    return {'colunas': ['Nome do Cartão', 'Tipo', 'Driver Instalado', 'Slot'], 'itens': itens}


def interfaces_fisicas():
    r = []
    for p in lista('/sys/class/net/*'):
        if existe(p + '/device'):
            r.append(os.path.basename(p))
    return r


def sec_ethernet(extra):
    itens = []
    for i in interfaces_fisicas():
        if existe(f'/sys/class/net/{i}/wireless') or existe(f'/sys/class/net/{i}/phy80211'):
            continue
        p = f'/sys/class/net/{i}'
        vel = ler(p + '/speed')
        kv = [L(0, i), L(1, 'Tipo', 'Ethernet'), L(1, 'Driver', ligacao(p + '/device/driver') or '—'),
              L(1, 'Endereço MAC', ler(p + '/address') or '—', True),
              L(1, 'Estado', {'up': 'Ativo', 'down': 'Inativo'}.get(ler(p + '/operstate'), ler(p + '/operstate'))),
              L(1, 'Velocidade', f'{vel} Mb/s' if vel.isdigit() and int(vel) > 0 else '—'),
              L(1, 'MTU', ler(p + '/mtu') or '—')]
        itens.append(item([i, ligacao(p + '/device/driver') or '—'], kv))
    if not itens:
        return {'vazio': SEM_INFO}
    return {'colunas': ['Interface', 'Driver'], 'itens': itens}


def sec_thunderbolt(extra):
    kv = []
    for p in lista('/sys/bus/thunderbolt/devices/*'):
        if not existe(p + '/device_name'):
            continue
        kv += [L(0, ler(p + '/device_name')), L(1, 'Fabricante', ler(p + '/vendor_name') or '—'),
               L(1, 'ID Único', ler(p + '/unique_id') or '—', True),
               L(1, 'Autorizado', sim(ler(p + '/authorized') == '1'))]
    if not kv:
        for d in lspci():
            if 'thunderbolt' in (d.get('Device', '') + d.get('Class', '')).lower():
                kv += [L(0, sem_id(d.get('Device'))), L(1, 'Fabricante', sem_id(d.get('Vendor'))),
                       L(1, 'Driver', d.get('Driver', 'Nenhum')), L(1, 'Dispositivos', 'Nenhum dispositivo conectado')]
    return {'kv': kv} if kv else {'vazio': 'Nenhum barramento Thunderbolt/USB4 encontrado.'}


def sec_impressoras(extra):
    out = rodar(['lpstat', '-p'], 4)
    if out is None:
        return {'vazio': 'O serviço de impressão (CUPS) não está instalado.'}
    uris = {}
    for linha in (rodar(['lpstat', '-v'], 4) or '').splitlines():
        m = re.match(r'device for (\S+): (.+)$', linha)
        if m:
            uris[m.group(1)] = m.group(2)
    padrao = (rodar(['lpstat', '-d'], 4) or '').rpartition(':')[2].strip()
    itens = [item([n, e], [L(0, n), L(1, 'Status', e), L(1, 'Padrão', sim(n == padrao)),
                           L(1, 'URI', uris.get(n, '—'))]) for n, e in parse_lpstat(out)]
    if not itens:
        return {'vazio': 'Nenhuma impressora configurada.'}
    return {'colunas': ['Impressora', 'Status'], 'itens': itens}


# ---------------------------------------------------------------- rede
def ip_json(*args):
    try:
        return json.loads(rodar(['ip', '-j', *args], 4) or '[]')
    except ValueError:
        return []


def tipo_interface(nome):
    if nome == 'lo':
        return 'Loopback'
    if existe(f'/sys/class/net/{nome}/wireless') or existe(f'/sys/class/net/{nome}/phy80211') or nome.startswith('wl'):
        return 'Wi-Fi'
    if nome.startswith(('tun', 'tap', 'wg', 'ppp')):
        return 'VPN'
    if existe(f'/sys/class/net/{nome}/bridge') or nome.startswith(('br', 'virbr', 'docker')):
        return 'Ponte'
    return 'Ethernet'


def sec_rede(extra):
    rotas = ip_json('route')
    gw = {r.get('dev'): r.get('gateway') for r in rotas if r.get('dst') == 'default'}
    dns = re.findall(r'^nameserver\s+(\S+)', ler('/run/systemd/resolve/resolv.conf') or ler('/etc/resolv.conf'), re.M)
    itens = []
    for i in ip_json('addr'):
        nome = i.get('ifname', '')
        if nome == 'lo':
            continue
        tipo = tipo_interface(nome)
        v4 = [a['local'] for a in i.get('addr_info', []) if a.get('family') == 'inet']
        v6 = [a['local'] for a in i.get('addr_info', []) if a.get('family') == 'inet6']
        ativo = 'UP' in i.get('flags', []) and i.get('operstate') in ('UP', 'UNKNOWN')
        kv = [L(0, tipo), L(1, 'Tipo', tipo), L(1, 'Nome do Dispositivo', nome),
              L(1, 'Endereço de Hardware (MAC)', i.get('address') or '—', True),
              L(1, 'Serviço Ativo', sim(ativo)), L(1, 'IPv4')]
        kv += [L(2, 'Endereços', ', '.join(v4) or '—'), L(2, 'Roteador', gw.get(nome) or '—'),
               L(2, 'Configuração', 'DHCP' if v4 else '—'), L(1, 'IPv6'), L(2, 'Endereços', ', '.join(v6) or '—'),
               L(1, 'DNS'), L(2, 'Servidores', ', '.join(dns) or '—'), L(1, 'MTU', str(i.get('mtu', '—')))]
        itens.append(item([tipo + (f' ({nome})' if tipo != 'Wi-Fi' or nome[:2] != 'wl' else ''), tipo,
                           ', '.join(v4) or '—', 'Ativo' if ativo else 'Inativo'], kv))
    if not itens:
        return {'vazio': SEM_INFO}
    return {'colunas': ['Nome', 'Tipo', 'Endereços IPv4', 'Estado'], 'itens': itens}


def sec_wifi(extra):
    ifs = [os.path.basename(p) for p in lista('/sys/class/net/*') if
           existe(p + '/wireless') or existe(p + '/phy80211')]
    if not ifs:
        return {'vazio': 'Nenhuma interface Wi-Fi encontrada.'}
    redes = parse_nmcli_t(rodar(['nmcli', '-t', '-f', 'IN-USE,SSID,CHAN,FREQ,RATE,SIGNAL,SECURITY,BSSID,MODE', 'device',
                                 'wifi', 'list', '--rescan', 'no'], 6) or '')
    kv = [L(0, 'Software'), L(1, 'Driver do Kernel', ', '.join(sorted({ligacao(f'/sys/class/net/{i}/device/driver')
                                                                       for i in ifs}))),
          L(0, 'Interfaces')]
    for i in ifs:
        p = f'/sys/class/net/{i}'
        dev = ler(p + '/device/device').replace('0x', '')
        ven = ler(p + '/device/vendor').replace('0x', '')
        estado = ler(p + '/operstate')
        kv += [L(1, i), L(2, 'Tipo de Placa', f'Wi-Fi (0x{ven.upper()}, 0x{dev.upper()})' if ven else 'Wi-Fi'),
               L(2, 'Endereço MAC', ler(p + '/address') or '—', True),
               L(2, 'Status', 'Conectado' if estado == 'up' else 'Desconectado')]
        atual = [r for r in redes if r and r[0] == '*']
        if atual:
            r = atual[0] + [''] * 9
            kv += [L(2, 'Informações da Rede Atual'), L(3, r[1] or '(oculta)'),
                   L(4, 'Modo PHY', '802.11' + ('ac' if r[3].startswith('5') else 'n') if r[3] else '—'),
                   L(4, 'Canal', f"{r[2]} ({'5 GHz' if r[3].startswith('5') else '2,4 GHz'})" if r[2] else '—'),
                   L(4, 'Tipo de Rede', 'Infraestrutura' if r[8] in ('Infra', '') else r[8]),
                   L(4, 'Segurança', r[6] or 'Nenhuma'), L(4, 'Sinal', f'{r[5]}%' if r[5] else '—'),
                   L(4, 'Taxa de Transmissão', r[4] or '—'), L(4, 'BSSID', r[7] or '—', True)]
        outras = [r + [''] * 9 for r in redes if r and r[0] != '*' and len(r) > 1 and r[1]]
        if outras:
            kv.append(L(2, 'Outras Redes Wi-Fi Locais'))
            for r in outras[:30]:
                kv += [L(3, r[1]), L(4, 'Canal', r[2] or '—'), L(4, 'Segurança', r[6] or 'Nenhuma'),
                       L(4, 'Sinal', f'{r[5]}%' if r[5] else '—')]
    return {'kv': kv}


def detalhes_conexao(uuid):
    out = rodar(['nmcli', '-t', '-f', 'connection.id,connection.type,connection.interface-name,connection.autoconnect,'
                 'ipv4.method,ipv4.addresses,ipv4.gateway,ipv4.dns,ipv6.method,802-11-wireless.ssid,proxy.method',
                 'connection', 'show', uuid], 4) or ''
    nomes = {'connection.id': 'Nome', 'connection.type': 'Tipo', 'connection.interface-name': 'Interface',
             'connection.autoconnect': 'Conectar Automaticamente', 'ipv4.method': 'Configurar IPv4',
             'ipv4.addresses': 'Endereços IPv4', 'ipv4.gateway': 'Roteador', 'ipv4.dns': 'Servidores DNS',
             'ipv6.method': 'Configurar IPv6', '802-11-wireless.ssid': 'Nome da Rede (SSID)', 'proxy.method': 'Proxies'}
    kv = []
    for campos in parse_nmcli_t(out):
        if len(campos) >= 2 and campos[0] in nomes:
            v = campos[1] or '—'
            v = {'yes': 'Sim', 'no': 'Não', 'auto': 'Automaticamente (DHCP)', 'manual': 'Manualmente',
                 'disabled': 'Desativado', 'none': 'Nenhum'}.get(v, v)
            kv.append(L(1, nomes[campos[0]], v))
    return kv


def sec_locais(extra):
    out = rodar(['nmcli', '-t', '-f', 'NAME,UUID,TYPE,AUTOCONNECT,DEVICE', 'connection', 'show'], 4)
    if out is None:
        return {'vazio': 'O NetworkManager não está instalado.'}
    tipos = {'802-11-wireless': 'Wi-Fi', '802-3-ethernet': 'Ethernet', 'vpn': 'VPN', 'wireguard': 'VPN (WireGuard)',
             'bridge': 'Ponte', 'loopback': 'Loopback', 'bluetooth': 'Bluetooth', 'gsm': 'Celular'}
    itens = []
    for c in parse_nmcli_t(out):
        if len(c) < 5 or c[2] == 'loopback':
            continue
        nome, uuid, tipo, auto, dev = c[:5]
        t = tipos.get(tipo, tipo)
        itens.append(item([nome, t, sim(auto == 'yes'), dev or '—'],
                          lambda uuid=uuid, nome=nome: [L(0, nome)] + detalhes_conexao(uuid)))
    if not itens:
        return {'vazio': 'Nenhum local de rede configurado.'}
    return {'colunas': ['Serviço', 'Tipo', 'Automático', 'Dispositivo'], 'itens': itens,
            'cabeca': [L(0, 'Locais'), L(1, 'Automático'), L(2, 'Ativo', 'Sim')]}


def sec_firewall(extra):
    conf = ler('/etc/ufw/ufw.conf')
    if not conf and not shutil.which('ufw'):
        return {'vazio': 'O firewall (ufw) não está instalado.'}
    ativo = re.search(r'^ENABLED\s*=\s*yes', conf, re.M) is not None
    log = (re.search(r'^LOGLEVEL\s*=\s*(\w+)', conf, re.M) or [None, 'low'])[1]
    pol = (re.search(r'^DEFAULT_INPUT_POLICY="?(\w+)', ler('/etc/default/ufw'), re.M) or [None, 'DROP'])[1]
    kv = [L(0, 'Configurações do Firewall'),
          L(1, 'Modo', 'Limitar conexões de entrada' if ativo else 'Permitir todas as conexões de entrada'),
          L(1, 'Firewall', 'Ativado' if ativo else 'Desativado'),
          L(1, 'Registro', 'Desativado' if log == 'off' else f'Sim ({log})'),
          L(1, 'Modo Furtivo', sim(ativo and pol == 'DROP'))]
    r = {'kv': kv}
    regras = [l for l in extra.get('admin', '').splitlines() if re.match(r'^\S.*\s(ALLOW|DENY|REJECT|LIMIT)\b', l)]
    if regras:
        kv.append(L(1, 'Regras'))
        for l in regras:
            partes = re.split(r'\s{2,}', l.strip())
            kv.append(L(2, partes[0], ' '.join(partes[1:])))
    elif shutil.which('ufw'):
        r['admin'] = ('As regras do firewall requerem administrador.', ['pkexec', 'ufw', 'status', 'verbose'])
    return r


def sec_volumes(extra):
    itens = []
    for linha in ler('/proc/mounts').splitlines():
        p = linha.split()
        if len(p) < 3 or not re.match(r'(nfs4?|cifs|smb3|fuse\.sshfs|davfs|fuse\.rclone|9p)$', p[2]):
            continue
        orig, mp, fs = p[0], p[1].replace('\\040', ' '), p[2]
        nome = os.path.basename(mp) or mp
        itens.append(item([nome, fs.replace('fuse.', '').upper(), orig],
                          [L(0, nome), L(1, 'Tipo', fs.replace('fuse.', '').upper()), L(1, 'Montado de', orig),
                           L(1, 'Ponto de Montagem', mp), L(1, 'Automontado', sim('x-systemd.automount' in linha))]))
    for g in lista(f'/run/user/{os.getuid()}/gvfs/*'):
        b = os.path.basename(g)
        tipo, _, resto = b.partition(':')
        campos = dict(x.split('=', 1) for x in resto.split(',') if '=' in x)
        nome = campos.get('share') or campos.get('host') or campos.get('server') or b
        itens.append(item([nome, tipo.upper(), campos.get('server') or campos.get('host') or '—'],
                          [L(0, nome), L(1, 'Tipo', tipo.upper()),
                           L(1, 'Servidor', campos.get('server') or campos.get('host') or '—'),
                           L(1, 'Ponto de Montagem', g), L(1, 'Automontado', 'Não')]))
    if not itens:
        return {'vazio': 'Nenhum volume de rede montado.'}
    return {'colunas': ['Nome', 'Tipo', 'Montado de'], 'itens': itens}


# ---------------------------------------------------------------- software
def os_release():
    d = {}
    for linha in ler('/etc/os-release').splitlines():
        k, _, v = linha.partition('=')
        d[k] = v.strip('"')
    return d


def versao_pacote(pkg):
    out = rodar(['dpkg-query', '-W', '-f', '${Version}', pkg], 4)
    return (out or '').strip()


def sec_software(extra):
    osr = os_release()
    sist = nome_marca('sistema.nome', '')
    versao = osr.get('PRETTY_NAME', 'Linux')
    if sist and sist not in versao:
        versao = f'{sist} ({versao})'
    try:
        u = pwd.getpwuid(os.getuid())
        usuario = f"{(u.pw_gecos.split(',')[0] or u.pw_name)} ({u.pw_name})"
    except KeyError:
        usuario = str(os.getuid())
    raiz_dev = (rodar(['findmnt', '-no', 'SOURCE', '/'], 3) or '').strip()
    sb = ler_bytes((lista('/sys/firmware/efi/efivars/SecureBoot-*') or [''])[0]) if existe('/sys/firmware/efi') else b''
    try:
        uptime = float(ler('/proc/uptime', '0').split()[0])
    except (ValueError, IndexError):
        uptime = 0
    sessao = os.environ.get('XDG_SESSION_TYPE', '')
    plasma = versao_pacote('plasma-workspace')
    kv = [L(0, 'Visão Geral do Software do Sistema'),
          L(1, 'Versão do Sistema', versao),
          L(1, 'Versão do Kernel', 'Linux ' + (ler('/proc/sys/kernel/osrelease') or platform.release())),
          L(1, 'Volume de Inicialização', os.path.basename(raiz_dev) or '—'),
          L(1, 'Modo de Inicialização', 'Normal'),
          L(1, 'Firmware', 'UEFI' if existe('/sys/firmware/efi') else 'BIOS (legado)'),
          L(1, 'Inicialização Segura', ('Ativada' if sb[-1:] == b'\x01' else 'Desativada') if sb else '—'),
          L(1, 'Nome do Computador', ler('/proc/sys/kernel/hostname') or platform.node(), True),
          L(1, 'Nome do Usuário', usuario, True),
          L(1, 'Ambiente Gráfico', ('KDE Plasma ' + plasma.split('-')[0].split(':')[-1] if plasma else 'KDE Plasma') +
            (f' ({sessao.upper() if sessao == "x11" else sessao.capitalize()})' if sessao else '')),
          L(1, 'Tempo Desde a Inicialização', fmt_duracao(uptime))]
    return {'kv': kv}


PASTAS_APPS = ['/usr/share/applications', '/usr/local/share/applications', '/var/lib/snapd/desktop/applications',
               '/var/lib/flatpak/exports/share/applications']


def sec_aplicativos(extra):
    arquivos = []
    for d in PASTAS_APPS + [os.path.expanduser('~/.local/share/applications'),
                            os.path.expanduser('~/.local/share/flatpak/exports/share/applications')]:
        arquivos += lista(d + '/*.desktop')
    apps = []
    for a in arquivos:
        d = parse_desktop(ler(a))
        if d.get('Type', 'Application') != 'Application' or d.get('NoDisplay') == 'true' or d.get('Hidden') == 'true':
            continue
        if not d.get('Name'):
            continue
        apps.append((a, d))
    # pacote e versão: duas chamadas ao dpkg para todos os arquivos
    pacote, versoes, manut = {}, {}, {}
    deb = [a for a, _ in apps if a.startswith('/usr/share/')]
    if deb and not raiz():
        for linha in (rodar(['dpkg-query', '-S', *deb], 10, True) or '').splitlines():
            p, _, f = linha.partition(': ')
            pacote[f.strip()] = p.split(':')[0].split(',')[0].strip()
    elif deb:
        for linha in (rodar(['dpkg-query', '-S', *[os.path.basename(a) for a in deb]], 10, True) or '').splitlines():
            p, _, f = linha.partition(': ')
            pacote['/usr/share/applications/' + os.path.basename(f.strip())] = p.split(':')[0].strip()
    if pacote:
        out = rodar(['dpkg-query', '-W', '-f', '${Package}\t${Version}\t${Maintainer}\n', *sorted(set(pacote.values()))], 10, True)
        for linha in (out or '').splitlines():
            p = linha.split('\t')
            if len(p) >= 3:
                versoes[p[0]], manut[p[0]] = p[1], p[2]
    sist = nome_marca('sistema.nome', 'Pomar OS')
    itens = []
    for a, d in apps:
        pkg = pacote.get(a, '')
        if '/snapd/' in a:
            origem = 'Snap Store'
        elif 'flatpak' in a:
            origem = 'Flathub'
        elif a.startswith('/usr/local/'):
            origem = sist
        elif pkg:
            origem = 'Ubuntu' if 'ubuntu' in manut.get(pkg, '').lower() else 'Desenvolvedor Identificado'
        elif a.startswith(os.path.expanduser('~')):
            origem = 'Usuário'
        else:
            origem = 'Desconhecido'
        ver = versoes.get(pkg, '')
        ver_c = re.sub(r'^\d+:', '', ver).split('-')[0].split('+')[0] if ver else (__version__ if
                                                                                    os.path.basename(a).startswith('macbook-') else '—')
        try:
            mt = os.path.getmtime(cam(a))
        except OSError:
            mt = 0
        kv = [L(0, d['Name']), L(1, 'Versão', ver_c), L(1, 'Obtido de', origem), L(1, 'Última Modificação', fmt_data(mt)),
              L(1, 'Tipo', 'Aplicativo'), L(1, 'Local', a)]
        if d.get('Exec'):
            kv.append(L(1, 'Executável', re.sub(r'\s+%[a-zA-Z]', '', d['Exec'])))
        if pkg:
            kv += [L(1, 'Pacote', pkg), L(1, 'Versão do Pacote', ver or '—')]
        if d.get('Comment'):
            kv.append(L(1, 'Descrição', d.get('Comment[pt_BR]') or d['Comment']))
        itens.append(item([d['Name'], ver_c, origem, (fmt_data(mt), mt)], kv))
    itens.sort(key=lambda i: i['c'][0].lower())
    if not itens:
        return {'vazio': SEM_INFO}
    return {'colunas': ['Nome do Aplicativo', 'Versão', 'Obtido de', 'Última Modificação'], 'itens': itens}


def detalhes_modulo(nome, base):
    out = rodar(['modinfo', nome], 4) or ''
    nomes = {'filename': 'Local', 'description': 'Descrição', 'author': 'Autor', 'license': 'Licença',
             'version': 'Versão', 'firmware': 'Firmware', 'depends': 'Dependências', 'signer': 'Assinado por',
             'vermagic': 'Versão do Kernel'}
    kv = list(base)
    vistos = {}
    for linha in out.splitlines():
        k, _, v = linha.partition(':')
        k = k.strip()
        if k in nomes and v.strip():
            vistos.setdefault(k, []).append(v.strip())
    for k in nomes:
        if k in vistos:
            v = vistos[k]
            kv.append(L(1, nomes[k], v[0] if len(v) == 1 else ', '.join(v[:6]) + ('…' if len(v) > 6 else '')))
    return kv


def sec_extensoes(extra):
    kver = ler('/proc/sys/kernel/osrelease') or platform.release()
    itens = []
    for linha in ler('/proc/modules').splitlines():
        p = linha.split()
        if len(p) < 4:
            continue
        nome, tam, refs, usados = p[0], int(p[1]), p[2], p[3].strip(',-').replace(',', ', ')
        taint = ler(f'/sys/module/{nome}/taint')
        ver = ler(f'/sys/module/{nome}/version') or kver
        origem = 'Terceiros' if 'O' in taint else 'Kernel Linux'
        base = [L(0, nome), L(1, 'Versão', ver), L(1, 'Obtido de', origem), L(1, 'Carregada', 'Sim'),
                L(1, 'Tamanho', fmt_bytes(tam)), L(1, 'Referências', refs), L(1, 'Usada por', usados or '—'),
                L(1, 'Assinatura', 'Não assinada' if 'E' in taint else 'Válida')]
        itens.append(item([nome, ver, origem, (fmt_bytes(tam), tam), usados or '—'],
                          lambda nome=nome, base=base: detalhes_modulo(nome, base)))
    itens.sort(key=lambda i: i['c'][0])
    if not itens:
        return {'vazio': SEM_INFO}
    return {'colunas': ['Nome da Extensão', 'Versão', 'Obtido de', 'Tamanho', 'Usada por'], 'itens': itens}


def sec_fontes(extra):
    out = rodar(['fc-list', '-f', '%{family[0]}|%{style[0]}|%{file}|%{fontformat}\n'], 15)
    if out is None:
        return {'vazio': 'O fontconfig não está instalado.'}
    fam = {}
    casa = os.path.expanduser('~')
    for linha in out.splitlines():
        p = linha.split('|')
        if len(p) < 4 or not p[0]:
            continue
        fam.setdefault(p[0], []).append((p[1], p[2], p[3]))
    itens = []
    for nome in sorted(fam, key=str.lower):
        estilos = sorted(fam[nome])
        fmt = estilos[0][2] or '—'
        fmt = {'CFF': 'OpenType PostScript', 'TrueType': 'TrueType'}.get(fmt, fmt)
        local = 'Usuário' if all(f.startswith(casa) for _, f, _ in estilos) else 'Sistema'
        kv = [L(0, nome), L(1, 'Tipo', fmt), L(1, 'Local', local), L(1, 'Válida', 'Sim'), L(1, 'Ativada', 'Sim'),
              L(1, 'Estilos')]
        for est, f, _ in estilos[:40]:
            kv.append(L(2, est or 'Regular', f))
        itens.append(item([nome, str(len(estilos)), fmt, local], kv))
    if not itens:
        return {'vazio': SEM_INFO}
    return {'colunas': ['Família', 'Estilos', 'Tipo', 'Local'], 'itens': itens}


def sec_inicio(extra):
    entradas = {}
    for d, onde in (('/etc/xdg/autostart', 'Sistema'), (os.path.expanduser('~/.config/autostart'), 'Usuário')):
        for a in lista(d + '/*.desktop'):
            entradas[os.path.basename(a)] = (a, onde, parse_desktop(ler(a)))
    itens = []
    de = os.environ.get('XDG_CURRENT_DESKTOP', 'KDE').split(':')
    for b, (a, onde, d) in sorted(entradas.items()):
        if not d.get('Name'):
            continue
        so = [x for x in d.get('OnlyShowIn', '').split(';') if x]
        nao = [x for x in d.get('NotShowIn', '').split(';') if x]
        ativo = d.get('Hidden') != 'true' and d.get('X-GNOME-Autostart-enabled') != 'false' and \
            (not so or any(x in so for x in de)) and not any(x in nao for x in de)
        kv = [L(0, d['Name']), L(1, 'Tipo', 'Item de Início'), L(1, 'Ativado', sim(ativo)), L(1, 'Local', a),
              L(1, 'Escopo', onde), L(1, 'Comando', re.sub(r'\s+%[a-zA-Z]', '', d.get('Exec', '—')))]
        itens.append(item([d['Name'], 'Item de Início', sim(ativo), onde], kv))
    out = rodar(['systemctl', '--user', 'list-unit-files', '--state=enabled', '--type=service', '--no-legend',
                 '--no-pager'], 4)
    for linha in (out or '').splitlines():
        p = linha.split()
        if p:
            nome = p[0].replace('.service', '')
            itens.append(item([nome, 'Serviço do Usuário', 'Sim', 'systemd'],
                              [L(0, nome), L(1, 'Tipo', 'Serviço do Usuário (systemd)'), L(1, 'Ativado', 'Sim'),
                               L(1, 'Unidade', p[0])]))
    if not itens:
        return {'vazio': 'Nenhum item de início.'}
    return {'colunas': ['Nome', 'Tipo', 'Ativado', 'Local'], 'itens': itens}


def cauda(p, limite=65536):
    """Últimos `limite` bytes de um arquivo de texto (ou .gz), começando numa linha inteira."""
    try:
        if p.endswith('.gz'):
            with gzip.open(cam(p), 'rb') as f:
                dados = f.read()[-limite:]
        else:
            with open(cam(p), 'rb') as f:
                f.seek(0, 2)
                tam = f.tell()
                f.seek(max(0, tam - limite))
                dados = f.read()
                if tam > limite:
                    dados = dados.partition(b'\n')[2]
        return dados.decode('utf-8', 'replace')
    except (OSError, EOFError):
        return ''


def logs_legiveis():
    """Arquivos de texto legíveis em /var/log (um nível de subpasta), sem os binários."""
    r = []
    for p in lista('/var/log/*') + lista('/var/log/*/*'):
        b = os.path.basename(p)
        if b in ('wtmp', 'btmp', 'lastlog', 'faillog') or '/journal' in p or '/private' in p:
            continue
        real = cam(p)
        if os.path.isfile(real) and os.access(real, os.R_OK):
            r.append(p)
    return r


def sec_logs(extra):
    itens = []
    descr = {'syslog': 'Mensagens do sistema', 'kern.log': 'Mensagens do kernel', 'auth.log': 'Autenticação',
             'dpkg.log': 'Pacotes instalados (dpkg)', 'Xorg.0.log': 'Servidor gráfico (X11)', 'boot.log': 'Inicialização',
             'history.log': 'Histórico do apt', 'term.log': 'Terminal do apt', 'alternatives.log': 'Alternativas',
             'apport.log': 'Relatórios de falhas', 'ufw.log': 'Firewall', 'sddm.log': 'Tela de login'}
    for p in logs_legiveis():
        try:
            st = os.stat(cam(p))
        except OSError:
            continue
        b = os.path.basename(p)
        d = descr.get(re.sub(r'\.\d+(\.gz)?$', '', b), '—')
        itens.append(item([b, d, (fmt_data(st.st_mtime), st.st_mtime)],
                          [L(0, b), L(1, 'Local', p), L(1, 'Descrição', d), L(1, 'Tamanho', fmt_bytes(st.st_size)),
                           L(1, 'Modificação', fmt_data(st.st_mtime))],
                          texto=lambda p=p: cauda(p)))
    itens.sort(key=lambda i: -i['c'][2][1])
    if not itens:
        return {'vazio': 'Nenhum log legível.'}
    return {'colunas': ['Nome do Log', 'Descrição', 'Modificação'], 'itens': itens}


def sec_instalacoes(extra):
    regs = []
    for p in sorted(lista('/var/log/apt/history.log*'), key=lambda x: (len(x), x)):
        if p.endswith('.gz'):
            try:
                with gzip.open(cam(p), 'rt', errors='replace') as f:
                    regs += parse_apt_historico(f.read())
            except (OSError, EOFError):
                pass
        else:
            regs += parse_apt_historico(ler(p))
    if not regs:
        return {'vazio': 'Nenhuma instalação registrada.'}
    acao = {'Install': 'Instalação', 'Upgrade': 'Atualização', 'Remove': 'Remoção', 'Purge': 'Remoção',
            'Reinstall': 'Reinstalação', 'Downgrade': 'Versão anterior'}
    regs.sort(key=lambda r: r[0], reverse=True)
    itens = []
    for data, k, nome, ver, auto in regs[:5000]:
        origem = acao[k] + (' (dependência)' if auto else '')
        try:
            ts = time.mktime(time.strptime(data, '%Y-%m-%d %H:%M:%S'))
        except ValueError:
            ts = 0
        itens.append(item([nome, ver, origem, (fmt_data(ts), ts)],
                          [L(0, nome), L(1, 'Versão', ver), L(1, 'Origem', 'apt'), L(1, 'Ação', origem),
                           L(1, 'Data da Instalação', fmt_data(ts))]))
    return {'colunas': ['Nome do Software', 'Versão', 'Origem', 'Data da Instalação'], 'itens': itens}


def sec_idioma(extra):
    loc = {k: v.strip('"') for k, _, v in (l.partition('=') for l in ler('/etc/default/locale').splitlines()) if v}
    tec = {k: v.strip('"') for k, _, v in (l.partition('=') for l in ler('/etc/default/keyboard').splitlines()) if v}
    fuso = ler('/etc/timezone')
    if not fuso:
        try:
            fuso = os.readlink(cam('/etc/localtime')).split('zoneinfo/')[-1]
        except OSError:
            fuso = '—'
    lang = os.environ.get('LANG') or loc.get('LANG', '—')
    kv = [L(0, 'Configurações do Sistema'), L(1, 'Idioma do Sistema', loc.get('LANG', '—')),
          L(1, 'Formato de Hora', loc.get('LC_TIME', loc.get('LANG', '—'))), L(1, 'Fuso Horário', fuso),
          L(1, 'Teclado', tec.get('XKBLAYOUT', '—') + (f" ({tec['XKBVARIANT']})" if tec.get('XKBVARIANT') else '')),
          L(0, 'Configurações do Usuário Ativo'), L(1, 'Idioma', lang),
          L(1, 'Idiomas Preferidos', os.environ.get('LANGUAGE', lang).replace(':', ', '))]
    return {'kv': kv}


# chave: (título, grupo, função). O grupo é a própria chave nos três nós de cima.
SECOES = [
    ('hardware', 'Hardware', None, sec_hardware),
    ('armazenamento', 'Armazenamento', 'hardware', sec_armazenamento),
    ('audio', 'Áudio', 'hardware', sec_audio),
    ('bluetooth', 'Bluetooth', 'hardware', sec_bluetooth),
    ('camera', 'Câmera', 'hardware', sec_camera),
    ('cartaosd', 'Cartão SD', 'hardware', sec_cartao_sd),
    ('energia', 'Energia', 'hardware', sec_energia),
    ('ethernet', 'Ethernet', 'hardware', sec_ethernet),
    ('graficos', 'Gráficos/Monitores', 'hardware', sec_graficos),
    ('gravacao', 'Gravação de Disco', 'hardware', sec_gravacao),
    ('impressoras', 'Impressoras', 'hardware', sec_impressoras),
    ('memoria', 'Memória', 'hardware', sec_memoria),
    ('pci', 'PCI', 'hardware', sec_pci),
    ('sata', 'SATA', 'hardware', sec_sata),
    ('thunderbolt', 'Thunderbolt/USB4', 'hardware', sec_thunderbolt),
    ('usb', 'USB', 'hardware', sec_usb),
    ('rede', 'Rede', None, sec_rede),
    ('firewall', 'Firewall', 'rede', sec_firewall),
    ('locais', 'Locais', 'rede', sec_locais),
    ('volumes', 'Volumes', 'rede', sec_volumes),
    ('wifi', 'Wi-Fi', 'rede', sec_wifi),
    ('software', 'Software', None, sec_software),
    ('aplicativos', 'Aplicativos', 'software', sec_aplicativos),
    ('extensoes', 'Extensões', 'software', sec_extensoes),
    ('fontes', 'Fontes', 'software', sec_fontes),
    ('idioma', 'Idioma e Região', 'software', sec_idioma),
    ('instalacoes', 'Instalações', 'software', sec_instalacoes),
    ('inicio', 'Itens de Início', 'software', sec_inicio),
    ('logs', 'Logs', 'software', sec_logs),
]
TITULO = {k: t for k, t, _, _ in SECOES}
GRUPO = {k: (g or k) for k, _, g, _ in SECOES}
FUNCAO = {k: f for k, _, _, f in SECOES}
# o título do nó de grupo no relatório, como o Mac: "Visão Geral do Hardware"
TITULO_LONGO = {'hardware': 'Visão Geral do Hardware', 'rede': 'Rede', 'software': 'Visão Geral do Software do Sistema'}


def coletar(chave, extra=None):
    """Lê uma seção; nunca levanta exceção (a seção mostra o erro)."""
    try:
        return FUNCAO[chave](extra or {})
    except Exception as e:                                          # noqa: BLE001 - qualquer falha vira texto
        return {'vazio': f'Não foi possível ler esta seção ({type(e).__name__}: {e}).'}


def detalhes_item(it):
    kv = it.get('kv')
    if callable(kv):
        try:
            kv = kv()
        except Exception:                                           # noqa: BLE001
            kv = []
        it['kv'] = kv
    return kv or []


# ================================================================ relatório (texto e JSON)
def linhas_texto(kv, ocultar, recuo=0):
    r = []
    for nivel, k, v, s in kv:
        esp = '    ' * (nivel + recuo)
        if v is None:
            r.append(f'{esp}{k}:')
        else:
            r.append(f'{esp}{k}: {mascarar(v, s, ocultar)}')
    return r


def relatorio_texto(dados, ocultar):
    """dados: {chave: resultado}. Texto no formato do "Exportar como Texto" do Mac."""
    saida = [f'{titulo_app()} — {nome_modelo()} — {time.strftime("%d/%m/%Y %H:%M")}', '']
    for grupo in ('hardware', 'rede', 'software'):
        saida += [f'{TITULO[grupo]}:', '']
        for k, t, g, _ in SECOES:
            if GRUPO[k] != grupo or k not in dados:
                continue
            res = dados[k]
            saida.append(f'    {TITULO_LONGO.get(k, t)}:')
            saida.append('')
            if res.get('vazio'):
                saida += [f'        {res["vazio"]}', '']
                continue
            saida += linhas_texto(res.get('cabeca', []), ocultar, 2)
            kv = res.get('kv', [])
            if kv and kv[0][2] is None and kv[0][1] == TITULO_LONGO.get(k, t):
                kv = [(n - 1, a, b, c) for n, a, b, c in kv[1:]]     # o título já saiu acima
            saida += linhas_texto(kv, ocultar, 2)
            cols = res.get('colunas')

            def itens_txt(lst, nivel):
                for it in lst:
                    kv = it['kv'] if isinstance(it['kv'], list) else [L(0, texto_col(it['c'][0]))] + [
                        L(1, cols[i], texto_col(c)) for i, c in enumerate(it['c'][1:], 1)]
                    saida.extend(linhas_texto(kv, ocultar, nivel))
                    saida.append('')
                    itens_txt(it.get('filhos') or [], nivel + 1)
            if cols:
                itens_txt(res.get('itens', []), 2)
            saida.append('')
    return '\n'.join(saida).rstrip() + '\n'


def relatorio_json(dados, ocultar):
    def kv_dict(kv):
        raiz_d, pilha = {}, [(-1, None)]
        alvo = {-1: raiz_d}
        for nivel, k, v, s in kv:
            pai = alvo.get(nivel - 1, raiz_d) if nivel > 0 else raiz_d
            if v is None:
                pai[k] = {}
                alvo[nivel] = pai[k]
            else:
                pai[k] = mascarar(v, s, ocultar)
        del pilha
        return raiz_d

    def itens_json(lst, cols):
        r = []
        for it in lst:
            d = {'colunas': dict(zip(cols, (texto_col(c) for c in it['c'])))}
            if isinstance(it['kv'], list) and it['kv']:
                d['detalhes'] = kv_dict(it['kv'])
            if it.get('filhos'):
                d['filhos'] = itens_json(it['filhos'], cols)
            r.append(d)
        return r
    saida = {'app': titulo_app(), 'modelo': nome_modelo(), 'data': time.strftime('%Y-%m-%dT%H:%M:%S'),
             'personal_info_hidden': bool(ocultar)}
    for grupo in ('hardware', 'rede', 'software'):
        g = saida.setdefault(TITULO[grupo], {})
        for k, t, _, _ in SECOES:
            if GRUPO[k] != grupo or k not in dados:
                continue
            res = dados[k]
            s = {}
            if res.get('vazio'):
                s['mensagem'] = res['vazio']
            if res.get('kv'):
                s.update(kv_dict(res['kv']))
            if res.get('colunas'):
                s['itens'] = itens_json(res.get('itens', []), res['colunas'])
            g[TITULO_LONGO.get(k, t)] = s
    return json.dumps(saida, ensure_ascii=False, indent=2) + '\n'


def textos_secao(res, ocultar=False):
    """Todo o texto de uma seção (para a busca)."""
    partes = []
    for _, k, v, s in res.get('kv', []) + res.get('cabeca', []):
        partes.append(k)
        if v:
            partes.append(str(mascarar(v, s, ocultar)))
    if res.get('vazio'):
        partes.append(res['vazio'])

    def itens_t(lst):
        for it in lst:
            partes.extend(texto_col(c) for c in it['c'])
            if isinstance(it['kv'], list):
                partes.extend(f'{k} {mascarar(v, s, ocultar) or ""}' for _, k, v, s in it['kv'])
            itens_t(it.get('filhos') or [])
    itens_t(res.get('itens', []))
    return '\n'.join(partes)


# ================================================================ interface
_TEMA = [0.0, None]


def tema_escuro():
    agora = time.monotonic()
    if _TEMA[1] is None or agora - _TEMA[0] > 2:
        forcado = os.environ.get('POMAR_TEMA')         # capturas: claro/escuro sem mexer na sessão
        try:
            if forcado in ('claro', 'escuro'):
                raise LookupError(forcado)
            with open(os.path.expanduser('~/.config/macbook-aparencia')) as f:
                v = f.read().strip() == 'escuro'
        except LookupError:
            v = forcado == 'escuro'
        except OSError:
            v = QApplication.palette().color(QPalette.Window).lightness() < 128
        _TEMA[:] = [agora, v]
    return _TEMA[1]


def cores():
    if tema_escuro():
        return {'fundo': QColor(30, 30, 32), 'lateral': QColor(42, 42, 45), 'barra': QColor(44, 44, 47),
                'texto': QColor(236, 236, 240), 'sub': QColor(152, 152, 157), 'linha': QColor(255, 255, 255, 24),
                'sel': QColor(255, 255, 255, 34), 'zebra': QColor(255, 255, 255, 9), 'campo': QColor(255, 255, 255, 22),
                'marca': QColor(255, 214, 10, 150), 'borda': QColor(0, 0, 0, 120)}
    return {'fundo': QColor(255, 255, 255), 'lateral': QColor(236, 236, 239), 'barra': QColor(246, 246, 248),
            'texto': QColor(28, 28, 30), 'sub': QColor(110, 110, 115), 'linha': QColor(0, 0, 0, 26),
            'sel': QColor(0, 0, 0, 26), 'zebra': QColor(0, 0, 0, 10), 'campo': QColor(0, 0, 0, 14),
            'marca': QColor(255, 214, 10, 170), 'borda': QColor(0, 0, 0, 40)}


def css(c):
    return f'rgba({c.red()},{c.green()},{c.blue()},{c.alpha()})'


def html_esc(t):
    return (str(t).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;'))


def destacar(t, busca):
    """Escapa e marca as ocorrências da busca."""
    t = html_esc(t)
    if not busca:
        return t
    return re.sub(re.escape(html_esc(busca)), lambda m: f'<span style="background:#ffd60a;color:#1c1c1e">'
                  f'{m.group(0)}</span>', t, flags=re.I)


def simbolo(nome, cor, tam=16):
    px = QPixmap(tam * 2, tam * 2)
    px.setDevicePixelRatio(2)
    px.fill(Qt.transparent)
    p = QPainter(px)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(tam / 24, tam / 24)
    p.setPen(QPen(cor, 2.0, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    if nome == 'lupa':
        p.drawEllipse(QRectF(4, 4, 12, 12))
        p.drawLine(QPointF(14.5, 14.5), QPointF(20, 20))
    elif nome == 'seta-d':
        p.drawPolyline(QPointF(9, 6), QPointF(15, 12), QPointF(9, 18))
    elif nome == 'seta-b':
        p.drawPolyline(QPointF(6, 9), QPointF(12, 15), QPointF(18, 9))
    elif nome == 'cadeado':
        p.drawRoundedRect(QRectF(5, 11, 14, 10), 2, 2)
        p.drawArc(QRectF(8, 4, 8, 12), 0, 180 * 16)
        p.drawLine(QPointF(8, 10), QPointF(8, 11))
        p.drawLine(QPointF(16, 10), QPointF(16, 11))
    p.end()
    return px


class Coleta(QThread):
    pronto = pyqtSignal(str, object)

    def __init__(self, chave, extra, pai):
        super().__init__(pai)
        self.chave, self.extra = chave, extra

    def run(self):
        self.pronto.emit(self.chave, coletar(self.chave, self.extra))


class ColetaTudo(QThread):
    progresso = pyqtSignal(str, object)

    def __init__(self, chaves, extras, pai):
        super().__init__(pai)
        self.chaves, self.extras = chaves, extras

    def run(self):
        for k in self.chaves:
            if self.isInterruptionRequested():
                return
            self.progresso.emit(k, coletar(k, self.extras.get(k)))


class DelegadoLateral(QStyledItemDelegate):
    """Lista de fonte do Mac: grupos em negrito, seleção arredondada."""

    def sizeHint(self, op, ind):
        return QSize(op.rect.width(), 22)

    def paint(self, p, op, ind):
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        c = cores()
        sel = bool(op.state & QStyle.State_Selected)
        grupo = not ind.parent().isValid()
        r = QRectF(op.rect)
        vista = op.widget
        if sel:
            caixa = QRectF(8, r.top() + 1, (vista.viewport().width() if vista else r.right()) - 16, r.height() - 2)
            cam_ = QPainterPath()
            cam_.addRoundedRect(caixa, 5, 5)
            p.fillPath(cam_, AZUL if (vista and vista.hasFocus()) else c['sel'])
        f = QFont(op.font)
        f.setWeight(QFont.DemiBold if grupo else QFont.Normal)
        p.setFont(f)
        foco = vista and vista.hasFocus()
        p.setPen(QColor(255, 255, 255) if sel and foco else c['texto'])
        if ind.data(Qt.UserRole + 1) == 'apagado':
            p.setOpacity(0.35)
        fm = QFontMetrics(f)
        x = r.left() + 4
        p.drawText(QRectF(x, r.top(), r.right() - x - 8, r.height()), Qt.AlignLeft | Qt.AlignVCenter,
                   fm.elidedText(ind.data(), Qt.ElideRight, int(r.right() - x - 8)))
        p.restore()


class DelegadoTabela(QStyledItemDelegate):
    """Linhas baixas como no Mac (o Kvantum deixa 30 px)."""

    def sizeHint(self, op, ind):
        return QSize(super().sizeHint(op, ind).width(), 21)


class Lateral(QTreeView):
    def paintEvent(self, e):
        p = QPainter(self.viewport())          # o Kvantum ignora o fundo da folha de estilo
        p.fillRect(self.viewport().rect(), cores()['lateral'])
        p.end()
        super().paintEvent(e)

    def drawBranches(self, p, r, ind):
        if not ind.parent().isValid() and self.model().hasChildren(ind):
            c = cores()
            sel = self.selectionModel().isSelected(ind) and self.hasFocus()
            px = simbolo('seta-b' if self.isExpanded(ind) else 'seta-d',
                         QColor(255, 255, 255) if sel else c['sub'], 11)
            p.drawPixmap(int(r.right() - 14), int(r.center().y() - 5), px)

    def drawRow(self, p, op, ind):
        if self.selectionModel().isSelected(ind):        # a seleção pinta a linha inteira, por baixo do triângulo
            p.save()
            p.setRenderHint(QPainter.Antialiasing)
            caixa = QRectF(8, op.rect.top() + 1, self.viewport().width() - 16, op.rect.height() - 2)
            cam_ = QPainterPath()
            cam_.addRoundedRect(caixa, 5, 5)
            p.fillPath(cam_, AZUL if self.hasFocus() else cores()['sel'])
            p.restore()
        super().drawRow(p, op, ind)


class Proxy(QSortFilterProxyModel):
    def lessThan(self, a, b):
        x, y = a.data(Qt.UserRole), b.data(Qt.UserRole)
        if x is not None and y is not None:
            try:
                return x < y
            except TypeError:
                pass
        return (a.data() or '').lower() < (b.data() or '').lower()


class BarraCaminho(QWidget):
    """A barra de baixo do Mac: Computador › Hardware › USB."""

    def __init__(self):
        super().__init__()
        self.partes = []
        self.aviso = ''
        self.setFixedHeight(26)

    def definir(self, partes, aviso=''):
        self.partes, self.aviso = partes, aviso
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        c = cores()
        p.fillRect(self.rect(), c['barra'])
        p.setPen(c['linha'] if tema_escuro() else QColor(0, 0, 0, 30))
        p.drawLine(0, 0, self.width(), 0)
        f = QFont(self.font())
        f.setPixelSize(12)
        p.setFont(f)
        fm = QFontMetrics(f)
        x = 12
        for i, t in enumerate(self.partes):
            if i:
                p.drawPixmap(x + 2, 8, simbolo('seta-d', c['sub'], 10))
                x += 16
            p.setPen(c['texto'] if i == len(self.partes) - 1 else c['sub'])
            p.drawText(x, 0, fm.horizontalAdvance(t) + 2, self.height(), Qt.AlignVCenter, t)
            x += fm.horizontalAdvance(t) + 4
        if self.aviso:
            p.setPen(c['sub'])
            p.drawText(self.rect().adjusted(0, 0, -200, 0), Qt.AlignVCenter | Qt.AlignRight, self.aviso)


class FaixaAdmin(QWidget):
    """Aviso "requer administrador" com o botão Autenticar…"""
    autenticar = pyqtSignal()

    def __init__(self):
        super().__init__()
        h = QHBoxLayout(self)
        h.setContentsMargins(38, 6, 10, 6)            # o cadeado é pintado no paintEvent
        self.texto = QLabel()
        self.botao = QPushButton('Autenticar…')
        self.botao.clicked.connect(self.autenticar)
        h.addWidget(self.texto, 1)
        h.addWidget(self.botao)

    def estilo(self):
        c = cores()
        self.texto.setStyleSheet(f'color: {css(c["sub"])}; font-size: 12px;')
        escuro = tema_escuro()
        self.botao.setStyleSheet(
            f'QPushButton {{ background: {"rgba(255,255,255,40)" if escuro else "white"}; color: {css(c["texto"])};'
            f' border: 1px solid {"rgba(255,255,255,30)" if escuro else "rgba(0,0,0,40)"}; border-radius: 6px;'
            f' padding: 3px 12px; font-size: 12px; }}'
            f' QPushButton:pressed {{ background: {"rgba(255,255,255,70)" if escuro else "rgb(230,230,232)"}; }}')
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.fillRect(self.rect(), cores()['barra'])
        p.setPen(cores()['linha'])
        p.drawLine(0, self.height() - 1, self.width(), self.height() - 1)
        p.drawPixmap(14, (self.height() - 16) // 2, simbolo('cadeado', cores()['sub'], 16))


class InfoSistema(QMainWindow):
    def __init__(self):
        super().__init__()
        self.cache = {}                 # chave → resultado
        self.extras = {}                # chave → {'admin': saída do pkexec} (só na memória)
        self.threads = []
        self.chave = None
        self.busca_t = ''
        self.tudo = None
        self.cfg_caminho = os.path.join(os.environ.get('XDG_CONFIG_HOME') or os.path.expanduser('~/.config'),
                                        'macbook-infosistema.json')
        try:
            with open(self.cfg_caminho) as f:
                self.cfg = json.load(f)
        except (OSError, ValueError):
            self.cfg = {}
        self.ocultar = bool(self.cfg.get('ocultar', False))
        m = nome_modelo()                         # como o Mac: o título é o modelo ("MacBook Pro")
        self.setWindowTitle(m if len(m) <= 32 else titulo_app())
        self.resize(*self.cfg.get('tamanho', (940, 620)))
        self.setMinimumSize(700, 440)
        self._montar()
        self._menus()
        self._estilo()
        self.escolher(self.cfg.get('secao', 'hardware') if self.cfg.get('secao') in FUNCAO else 'hardware')
        self.lateral.setFocus()                    # a seleção azul da barra lateral, como no Mac

    # ---------- montagem
    def _montar(self):
        central = QWidget()
        v = QVBoxLayout(central)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        self.div = QSplitter(Qt.Horizontal)
        self.div.setHandleWidth(1)
        self.div.setChildrenCollapsible(False)
        self.m_lat = QStandardItemModel()
        self.no = {}
        for k, t, g, _ in SECOES:
            it = QStandardItem(t)
            it.setData(k, Qt.UserRole)
            it.setEditable(False)
            if g is None:
                self.m_lat.appendRow(it)
            else:
                self.no[g].appendRow(it)
            self.no[k] = it
        self.lateral = Lateral()
        self.lateral.setObjectName('lateral')
        self.lateral.setModel(self.m_lat)
        self.lateral.setHeaderHidden(True)
        self.lateral.setItemDelegate(DelegadoLateral(self.lateral))
        self.lateral.setIndentation(16)
        self.lateral.setRootIsDecorated(True)
        self.lateral.setFrameShape(QFrame.NoFrame)
        self.lateral.setUniformRowHeights(True)
        self.lateral.expandAll()
        self.lateral.setMinimumWidth(170)
        self.lateral.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)   # rola pela roda, como as barras do Mac
        self.lateral.selectionModel().currentChanged.connect(
            lambda i, _: self.escolher(i.data(Qt.UserRole)) if i.isValid() else None)
        self.div.addWidget(self.lateral)

        direita = QWidget()
        dv = QVBoxLayout(direita)
        dv.setContentsMargins(0, 0, 0, 0)
        dv.setSpacing(0)
        self.admin = FaixaAdmin()
        self.admin.autenticar.connect(self.autenticar)
        self.admin.hide()
        dv.addWidget(self.admin)
        self.div_v = QSplitter(Qt.Vertical)
        self.div_v.setHandleWidth(1)
        self.div_v.setChildrenCollapsible(False)
        self.m_tab = QStandardItemModel()
        self.proxy = Proxy()
        self.proxy.setSourceModel(self.m_tab)
        self.proxy.setFilterCaseSensitivity(Qt.CaseInsensitive)
        self.proxy.setFilterKeyColumn(-1)
        self.proxy.setRecursiveFilteringEnabled(True)
        self.tabela = QTreeView()
        self.tabela.setObjectName('tabela')
        self.tabela.setModel(self.proxy)
        self.tabela.setAlternatingRowColors(True)
        self.tabela.setItemDelegate(DelegadoTabela(self.tabela))
        self.tabela.setSortingEnabled(True)
        self.tabela.setUniformRowHeights(True)
        self.tabela.setFrameShape(QFrame.NoFrame)
        self.tabela.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tabela.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.tabela.setAllColumnsShowFocus(True)
        self.tabela.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.tabela.header().setHighlightSections(False)
        self.tabela.header().setStretchLastSection(True)
        self.tabela.selectionModel().currentRowChanged.connect(lambda *_: self._item_escolhido())
        self.div_v.addWidget(self.tabela)
        self.detalhe = QTextBrowser()
        self.detalhe.setObjectName('detalhe')
        self.detalhe.setFrameShape(QFrame.NoFrame)
        self.detalhe.setOpenLinks(False)
        self.div_v.addWidget(self.detalhe)
        self.div_v.setSizes([260, 300])
        dv.addWidget(self.div_v, 1)
        self.div.addWidget(direita)
        self.div.setSizes([220, 720])
        self.div.setStretchFactor(1, 1)
        v.addWidget(self.div, 1)

        rodape = QWidget()
        rh = QHBoxLayout(rodape)
        rh.setContentsMargins(0, 0, 8, 0)
        rh.setSpacing(0)
        self.caminho = BarraCaminho()
        rh.addWidget(self.caminho, 1)
        self.busca = QLineEdit()
        self.busca.setObjectName('busca')
        self.busca.setPlaceholderText('Buscar')
        self.busca.setClearButtonEnabled(True)
        self.busca.setFixedWidth(190)
        self.busca.addAction(QIcon(simbolo('lupa', QColor(140, 140, 146), 14)), QLineEdit.LeadingPosition)
        self.busca.textChanged.connect(self._busca_mudou)
        self.rodape = rodape
        rh.addWidget(self.busca)
        v.addWidget(rodape)
        self.setCentralWidget(central)
        self._t_busca = QTimer(self)
        self._t_busca.setSingleShot(True)
        self._t_busca.setInterval(220)
        self._t_busca.timeout.connect(self.aplicar_busca)

    def _menus(self):
        def acao(menu, nome, atalho, f, marcavel=False):
            a = QAction(nome, self)
            if atalho:
                a.setShortcuts([QKeySequence(x) for x in (atalho if isinstance(atalho, (list, tuple)) else [atalho])])
            if marcavel:
                a.setCheckable(True)
            a.triggered.connect(f)
            menu.addAction(a)
            self.addAction(a)
            return a
        m = self.menuBar().addMenu('Arquivo')
        acao(m, 'Salvar…', 'Ctrl+S', self.salvar)
        acao(m, 'Exportar como Texto…', None, lambda: self.salvar('txt'))
        m.addSeparator()
        acao(m, 'Fechar', 'Ctrl+W', self.close)
        acao(m, f'Sair de {titulo_app()}', 'Ctrl+Q', self.close)
        m = self.menuBar().addMenu('Editar')
        acao(m, 'Copiar', ['Ctrl+C', 'Ctrl+Insert'], self.copiar)
        acao(m, 'Copiar Caminho da Seção', 'Ctrl+Alt+Shift+C', self.copiar_caminho)
        acao(m, 'Selecionar Tudo', 'Ctrl+A', self.selecionar_tudo)
        m.addSeparator()
        acao(m, 'Buscar', 'Ctrl+F', self.focar_busca)
        m = self.menuBar().addMenu('Visualizar')
        acao(m, 'Atualizar', 'Ctrl+R', self.atualizar)
        m.addSeparator()
        self.a_ocultar = acao(m, 'Ocultar Informações Pessoais', None, self.definir_ocultar, True)
        self.a_ocultar.setChecked(self.ocultar)
        m = self.menuBar().addMenu('Janela')
        acao(m, 'Minimizar', 'Ctrl+M', self.showMinimized)
        m = self.menuBar().addMenu('Ajuda')
        acao(m, f'Ajuda de {titulo_app()}', None, lambda: QMessageBox.information(
            self, titulo_app(), 'Escolha uma seção à esquerda. Nos itens com tabela, escolha um item para ver os '
            'detalhes embaixo.\n\n⌘R atualiza, ⌘F busca em todas as seções e ⌘S salva o relatório.'))

    def _estilo(self):
        _TEMA[1] = None
        c = cores()
        self.setStyleSheet(f"""
            QTreeView#lateral {{ background: {css(c['lateral'])}; color: {css(c['texto'])}; border: none;
                outline: none; font-size: 13px; }}
            QTreeView#lateral::item:selected {{ background: transparent; }}
            QTreeView#tabela {{ background: {css(c['fundo'])}; alternate-background-color: {css(c['zebra'])};
                color: {css(c['texto'])}; selection-background-color: {css(AZUL)}; selection-color: white;
                font-size: 12px; outline: none; border: none; }}
            QTreeView#tabela::item {{ padding: 2px 4px; border: none; }}
            QTreeView#tabela::item:selected {{ background: {css(AZUL)}; color: white; }}
            QHeaderView::section {{ background: {css(c['fundo'])}; color: {css(c['sub'])}; border: none;
                border-bottom: 1px solid {css(c['linha'])}; border-right: 1px solid {css(c['linha'])};
                padding: 4px 6px; font-size: 11px; font-weight: 600; }}
            QTextBrowser#detalhe {{ background: {css(c['fundo'])}; color: {css(c['texto'])}; border: none;
                border-top: 1px solid {css(c['linha'])}; }}
            QLineEdit#busca {{ background: {css(c['campo'])}; border: none; border-radius: 6px; padding: 2px 6px;
                color: {css(c['texto'])}; font-size: 12px; min-height: 18px; }}
            QSplitter::handle {{ background: {css(c['borda'])}; }}
            QScrollBar:vertical {{ background: transparent; width: 10px; margin: 0; }}
            QScrollBar::handle:vertical {{ background: {css(QColor(c['sub'].red(), c['sub'].green(), c['sub'].blue(), 110))}; border-radius: 3px; min-height: 30px;
                margin: 2px 2px 2px 2px; }}
            QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 0; }}
            QScrollBar::handle:horizontal {{ background: {css(QColor(c['sub'].red(), c['sub'].green(), c['sub'].blue(), 110))}; border-radius: 3px; min-width: 30px;
                margin: 2px; }}
            QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{
                background: transparent; border: none; width: 0; height: 0; }}
        """)
        self.rodape.setAutoFillBackground(True)
        pal = self.rodape.palette()
        pal.setColor(QPalette.Window, c['barra'])
        self.rodape.setPalette(pal)
        self.admin.estilo()
        if self.chave:
            self._item_escolhido()

    def changeEvent(self, e):
        if e.type() in (QEvent.PaletteChange, QEvent.ApplicationPaletteChange) and not getattr(self, '_estilando', 0):
            self._estilando = 1
            self._estilo()
            self._estilando = 0
        super().changeEvent(e)

    def closeEvent(self, e):
        self.cfg.update(secao=self.chave, tamanho=[self.width(), self.height()])
        self._gravar()
        if self.tudo:
            self.tudo.requestInterruption()
            self.tudo.wait(3000)
        for t in list(self.threads):
            t.wait(3000)
        super().closeEvent(e)

    def _gravar(self):
        try:
            os.makedirs(os.path.dirname(self.cfg_caminho), exist_ok=True)
            with open(self.cfg_caminho, 'w') as f:
                json.dump({k: self.cfg[k] for k in ('ocultar', 'secao', 'tamanho') if k in self.cfg}, f)
        except OSError:
            pass

    # ---------- seções
    def escolher(self, chave):
        if chave not in FUNCAO:
            return
        it = self.no[chave]
        ind = self.m_lat.indexFromItem(it)
        if self.lateral.currentIndex() != ind:
            self.lateral.setCurrentIndex(ind)      # chama escolher de novo pelo sinal
            return
        self.chave = chave
        self._caminho()
        if chave in self.cache:
            self.mostrar(chave)
        else:
            self._carregando()
            self.carregar(chave)

    def carregar(self, chave):
        if any(t.chave == chave for t in self.threads):
            return
        t = Coleta(chave, self.extras.get(chave), self)
        t.pronto.connect(self._pronto)
        t.finished.connect(lambda t=t: self.threads.remove(t) if t in self.threads else None)
        self.threads.append(t)
        t.start()

    def _pronto(self, chave, res):
        self.cache[chave] = res
        if chave == self.chave:
            self.mostrar(chave)

    def esperar(self, tempo=15):
        """Para os testes: espera as coletas em andamento."""
        fim = time.monotonic() + tempo
        while (self.threads or (self.tudo and self.tudo.isRunning())) and time.monotonic() < fim:
            QApplication.processEvents()
            time.sleep(0.01)
        QApplication.processEvents()

    def _carregando(self):
        self.admin.hide()
        self.tabela.hide()
        self.detalhe.setHtml(self._html_msg('Coletando informações…'))

    def _caminho(self):
        comp = nome_modelo() if self.ocultar else (ler('/proc/sys/kernel/hostname') or platform.node() or
                                                   nome_modelo())
        partes = [comp, TITULO[GRUPO[self.chave]]]
        if GRUPO[self.chave] != self.chave:
            partes.append(TITULO[self.chave])
        self.caminho.definir(partes)

    def mostrar(self, chave):
        res = self.cache[chave]
        adm = res.get('admin')
        self.admin.setVisible(bool(adm))
        if adm:
            self.admin.texto.setText(adm[0])
        self.m_tab.clear()
        cols = res.get('colunas')
        if cols:
            self.m_tab.setHorizontalHeaderLabels(cols)

            def linha(it):
                cel = []
                for c in it['c']:
                    s = QStandardItem(texto_col(c))
                    s.setEditable(False)
                    if isinstance(c, tuple):
                        s.setData(c[1], Qt.UserRole)
                    cel.append(s)
                cel[0].setData(it, Qt.UserRole + 2)
                for f in it.get('filhos') or []:
                    cel[0].appendRow(linha(f))
                return cel
            for it in res.get('itens', []):
                self.m_tab.appendRow(linha(it))
            self.tabela.setRootIsDecorated(bool(res.get('arvore')))
            self.tabela.sortByColumn(-1, Qt.AscendingOrder)
            self.proxy.sort(-1)
            if res.get('arvore'):
                self.tabela.expandAll()
            cab = self.tabela.header()
            larg = max(400, self.tabela.viewport().width())
            for i in range(len(cols)):
                self.tabela.resizeColumnToContents(i)
            for i in range(1, len(cols)):
                cab.resizeSection(i, min(max(cab.sectionSize(i) + 16, 80), 220))
            resto = larg - sum(cab.sectionSize(i) for i in range(1, len(cols) - 1)) - 60
            cab.resizeSection(0, max(180, min(cab.sectionSize(0) + 24, int(larg * 0.55), resto)))
            self.tabela.show()
        else:
            self.tabela.hide()
        self.aplicar_busca(so_atual=True)
        if cols and self.proxy.rowCount():
            self.tabela.setCurrentIndex(self.proxy.index(0, 0))
        self._item_escolhido()

    def item_atual(self):
        i = self.tabela.currentIndex()
        if not i.isValid() or self.tabela.isHidden():
            return None
        return self.proxy.mapToSource(i.siblingAtColumn(0)).data(Qt.UserRole + 2)

    def _item_escolhido(self):
        if not self.chave or self.chave not in self.cache:
            return
        res = self.cache[self.chave]
        if res.get('vazio') and not res.get('kv'):
            self.detalhe.setHtml(self._html_msg(res['vazio']))
            return
        kv = res.get('cabeca', []) + res.get('kv', []) if not res.get('colunas') else []
        texto = None
        if res.get('colunas'):
            it = self.item_atual()
            if it is None:
                kv = res.get('kv', [])
                if not kv:
                    self.detalhe.setHtml(self._html_msg('Escolha um item na lista acima.' if self.proxy.rowCount()
                                                        else 'Nenhum item corresponde à busca.'))
                    return
            else:
                kv = detalhes_item(it)
                if it.get('texto'):
                    try:
                        texto = it['texto']()
                    except Exception:                                   # noqa: BLE001
                        texto = ''
        self.detalhe.setHtml(self.html_kv(kv, texto))

    def _html_msg(self, t):
        c = cores()
        return (f'<div style="color:{css(c["sub"])}; font-size:13px; margin-top:30px" align="center">'
                f'{html_esc(t)}</div>')

    def html_kv(self, kv, texto=None):
        c = cores()
        b = self.busca_t
        h = [f'<table cellspacing="0" cellpadding="1" style="font-size:12.5px; color:{css(c["texto"])};'
             f' margin:10px 8px">']
        for nivel, k, v, s in kv:
            pad = 4 + nivel * 18
            if v is None:
                h.append(f'<tr><td colspan="2" style="padding-left:{pad}px; padding-top:{8 if nivel == 0 else 6}px;'
                         f' padding-bottom:3px; font-weight:600">{destacar(k, b)}:</td></tr>')
            else:
                val = mascarar(v, s, self.ocultar)
                h.append(f'<tr><td style="padding-left:{pad}px; padding-right:14px; color:{css(c["sub"])}"'
                         f' nowrap>{destacar(k, b)}:</td><td>{destacar(val, b)}</td></tr>')
        h.append('</table>')
        if texto is not None:
            linhas = texto.splitlines()
            if b:
                linhas = [l for l in linhas if b.lower() in l.lower()]
            corpo = '\n'.join(destacar(l, b) for l in linhas[-1500:]) or html_esc('(vazio)')
            h.append(f'<pre style="font-family:\'SF Mono\',Menlo,\'DejaVu Sans Mono\',monospace; font-size:11px;'
                     f' margin:6px 12px; color:{css(c["texto"])}">{corpo}</pre>')
        return ''.join(h)

    # ---------- administrador
    def autenticar(self):
        adm = (self.cache.get(self.chave) or {}).get('admin')
        if not adm:
            return
        chave = self.chave
        ok, saida = self._executar_admin(adm[1])
        if ok:
            self.extras[chave] = {'admin': saida}
            self.cache.pop(chave, None)
            if self.chave == chave:
                self._carregando()
            self.carregar(chave)
        elif saida:
            QMessageBox.warning(self, titulo_app(), saida)

    def _executar_admin(self, cmd):
        """Roda pelo pkexec (a senha fica com o polkit; nada é gravado). Os testes trocam este método."""
        if not shutil.which(cmd[0]):
            return False, 'O pkexec não está instalado.'
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=120, errors='replace',
                               env=dict(os.environ, LC_ALL='C', LANG='C'))
        except (OSError, subprocess.SubprocessError) as e:
            return False, str(e)
        finally:
            QApplication.restoreOverrideCursor()
        if r.returncode in (126, 127):
            return False, ''                         # autenticação cancelada
        return r.returncode == 0, r.stdout if r.returncode == 0 else (r.stderr.strip() or 'O comando falhou.')

    # ---------- ações
    def atualizar(self):
        self.cache.clear()
        if self.chave:
            self._carregando()
            self.carregar(self.chave)
        if self.busca_t:
            self._coletar_tudo()

    def definir_ocultar(self, v=None):
        self.ocultar = bool(self.a_ocultar.isChecked() if v is None or isinstance(v, bool) and v ==
                            self.a_ocultar.isChecked() else v)
        self.a_ocultar.setChecked(self.ocultar)
        self.cfg['ocultar'] = self.ocultar
        self._gravar()
        self._caminho()
        self._item_escolhido()

    def focar_busca(self):
        self.busca.setFocus()
        self.busca.selectAll()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape and self.busca.text():
            self.busca.clear()
            return
        super().keyPressEvent(e)

    def _busca_mudou(self, t):
        self._t_busca.start()

    def _coletar_tudo(self, ao_fim=None):
        faltam = [k for k in FUNCAO if k not in self.cache]
        if self.tudo and self.tudo.isRunning():
            return
        self.tudo = ColetaTudo(faltam, self.extras, self)
        self.tudo.progresso.connect(lambda k, r: (self.cache.__setitem__(k, r), self._marcar_lateral(),
                                                  self.caminho.definir(self.caminho.partes,
                                                                       f'Lendo {TITULO[k]}…')))
        self.tudo.finished.connect(lambda: (self.caminho.definir(self.caminho.partes), self._marcar_lateral(),
                                            ao_fim and ao_fim()))
        self.tudo.start()

    def aplicar_busca(self, so_atual=False):
        t = self.busca.text().strip()
        self.busca_t = t
        self.proxy.setFilterFixedString(t if self.cache.get(self.chave, {}).get('colunas') and t and
                                        t.lower() not in textos_secao({'kv': self.cache[self.chave].get('kv', [])})
                                        .lower() else '')
        if not so_atual:
            if t:
                self._coletar_tudo()
            self._marcar_lateral()
            self._item_escolhido()

    def _marcar_lateral(self):
        t = self.busca_t.lower()
        for k in FUNCAO:
            apagar = bool(t) and k in self.cache and t not in (TITULO[k] + '\n' + textos_secao(
                self.cache[k], self.ocultar)).lower()
            self.no[k].setData('apagado' if apagar else None, Qt.UserRole + 1)
        self.lateral.viewport().update()

    def secoes_encontradas(self):
        return [k for k in FUNCAO if self.no[k].data(Qt.UserRole + 1) != 'apagado']

    def copiar(self):
        w = QApplication.focusWidget()
        if isinstance(w, QLineEdit):
            w.copy()
            return
        if w is self.detalhe and self.detalhe.textCursor().hasSelection():
            self.detalhe.copy()
            return
        if w is self.tabela and self.tabela.selectionModel().selectedRows():
            linhas = []
            for i in self.tabela.selectionModel().selectedRows():
                it = self.proxy.mapToSource(i).data(Qt.UserRole + 2)
                if it:
                    linhas += linhas_texto(detalhes_item(it), self.ocultar) + ['']
            QApplication.clipboard().setText('\n'.join(linhas).rstrip() + '\n')
            return
        res = self.cache.get(self.chave) or {}
        QApplication.clipboard().setText(relatorio_texto({self.chave: res}, self.ocultar).split('\n', 2)[2])

    def copiar_caminho(self):
        QApplication.clipboard().setText(' ▸ '.join(self.caminho.partes))

    def selecionar_tudo(self):
        w = QApplication.focusWidget()
        if isinstance(w, QLineEdit):
            w.selectAll()
        elif w is self.tabela:
            self.tabela.selectAll()
        else:
            self.detalhe.setFocus()
            self.detalhe.selectAll()

    def salvar(self, formato=None):
        nome = re.sub(r'[/\\:]', '-', nome_modelo())
        pasta = os.path.expanduser('~/Documentos')
        if not os.path.isdir(pasta):
            pasta = os.path.expanduser('~')
        filtros = 'Texto (*.txt);;JSON (*.json)' if formato != 'txt' else 'Texto (*.txt)'
        arq, filtro = QFileDialog.getSaveFileName(self, 'Salvar Relatório do Sistema', os.path.join(pasta, nome + '.txt'),
                                                  filtros)
        if not arq:
            return None
        fmt = 'json' if arq.lower().endswith('.json') or ('JSON' in filtro and not arq.lower().endswith('.txt')) \
            else 'txt'
        if not arq.lower().endswith('.' + fmt):
            arq += '.' + fmt
        self.caminho.definir(self.caminho.partes, 'Coletando o relatório completo…')
        self._coletar_tudo(lambda: self.exportar(arq, fmt))
        return arq

    def exportar(self, arq, fmt):
        dados = {k: self.cache[k] for k in FUNCAO if k in self.cache}
        conteudo = relatorio_json(dados, self.ocultar) if fmt == 'json' else relatorio_texto(dados, self.ocultar)
        try:
            with open(arq, 'w', encoding='utf-8') as f:
                f.write(conteudo)
        except OSError as e:
            QMessageBox.warning(self, titulo_app(), f'Não foi possível salvar o relatório.\n{e}')
            return False
        self.caminho.definir(self.caminho.partes, f'Relatório salvo: {os.path.basename(arq)}')
        return True


def main():
    if '--version' in sys.argv:
        print(f'macbook-infosistema {__version__}')
        return
    secao = sys.argv[sys.argv.index('--secao') + 1] if '--secao' in sys.argv[:-1] else ''
    for k, v in (('XDG_CURRENT_DESKTOP', 'KDE'), ('KDE_FULL_SESSION', 'true'), ('KDE_SESSION_VERSION', '5')):
        os.environ.setdefault(k, v)
    from PyQt5.QtNetwork import QLocalServer, QLocalSocket
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    app = QApplication(sys.argv)
    __import__('importlib.util').util.find_spec('macmenu') and __import__('macmenu').instalar(app)
    s = QLocalSocket()
    s.connectToServer(SERVIDOR)
    if s.waitForConnected(300):                     # já aberto: traz para a frente (e abre a seção pedida)
        s.write(('mostrar ' + secao).encode())
        s.flush()
        s.waitForBytesWritten(300)
        return
    app.setApplicationName(titulo_app())
    app.setDesktopFileName('macbook-infosistema')
    app.setWindowIcon(QIcon.fromTheme('hwinfo', QIcon.fromTheme('computer')))
    j = InfoSistema()
    if secao:
        j.escolher(secao)
    QLocalServer.removeServer(SERVIDOR)
    srv = QLocalServer()
    srv.listen(SERVIDOR)

    def frente(dados=b''):
        pedido = bytes(dados).decode(errors='replace').split()
        if len(pedido) > 1:
            j.escolher(pedido[1])
        j.showNormal()
        j.raise_()
        j.activateWindow()

    def nova():
        con = srv.nextPendingConnection()
        con.readyRead.connect(lambda: frente(con.readAll()))
    srv.newConnection.connect(nova)
    j.show()
    sys.exit(app.exec_())


if __name__ == '__main__':
    main()
