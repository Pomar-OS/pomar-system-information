# Integrar: Informações do Sistema (`macbook-infosistema`)

Tudo está em `scripts/remote/arquivos/infosistema/`. Fora desta pasta, só uma linha de `macos/sobre.py` (item 2).
Sem pacote novo: usa `python3-pyqt5` e programas que já estão no sistema (`pciutils`, `util-linux`, `iproute2`,
`network-manager`, `fontconfig`, `kmod`; `dmidecode`, `ufw` e `cups-client` são opcionais: sem eles a seção diz
o que falta). O `pkexec` (polkit) já vem com o Plasma.

## 1. Instalação (75-macos.sh)

Junto dos outros apps do macOS (antes do bloco "7) Aplica agora na sessão aberta"):

```bash
# Informações do Sistema (estilo macOS): o "Mais Informações…" do Sobre abre este app
bash "$ARQ/infosistema/instalar.sh" || aviso "Informações do Sistema não instalado (fica o kinfocenter)"
```

No bloco `--remover`:

```bash
  bash "$ARQ/infosistema/instalar.sh" --remover || true
```

## 2. Sobre Este Mac (feito, mínimo)

`macos/sobre.py`: `import shutil` e o botão **Mais Informações…** abre `macbook-infosistema` (se não estiver
instalado, continua no `kinfocenter`):

```python
import json, os, platform, shutil, subprocess, sys
...
    # Informações do Sistema (macbook-infosistema); sem ele, o Centro de Informações do KDE
    mais.clicked.connect(lambda: subprocess.Popen(['macbook-infosistema'] if shutil.which('macbook-infosistema') else ['kinfocenter']))
```

O `sobre.py` não tem teste próprio; `py_compile` OK. (Opcional, não feito: no menu da maçã,
`macos/menumaca/contents/ui/main.qml`, um item "Informações do Sistema…" com `c: "macbook-infosistema"` logo abaixo
de `raiz.n.sobre`, como o ⌥ no menu Apple.)

## 3. Colheita/Apps (pasta Utilitários)

`macos/launchpad.py`, dicionário `MAPA`, na linha dos Utilitários:

```python
    'macbook-infosistema.desktop': UTILITARIOS,
```

(O `Categories=System;Monitor;` já cairia em Utilitários pelo `CATS_OUTROS`; a linha deixa explícito.)

## 4. Testes (85-testes.sh)

```bash
teste_app "Informações do Sistema" infosistema/teste_infosistema.py /usr/local/bin/macbook-infosistema
```

Na checagem "Programas do menu da maçã", acrescentar `macbook-infosistema` à lista.
Capturas (bloco `app NN-nome comando`):

```bash
  app 54-informacoes-do-sistema  macbook-infosistema --secao hardware
  app 54b-informacoes-do-sistema-aplicativos macbook-infosistema --secao aplicativos
```

## 5. Marca

Chave nova `infosistema`: `pomar` e `apple` = "Informações do Sistema" (o nome do macOS em português; pode ficar
sem chave, o padrão do app já é esse). Para o `PADRAO` de `comum/marca.py` e `marca/pomar/nomes`,
`marca/apple/nomes`:

```
infosistema=Informações do Sistema
infosistema.genero=f
```

## 6. docs/DECISOES.md

| Data | Decisão | Motivo |
|---|---|---|
| 2026-12-24 | Informações do Sistema próprio (`macbook-infosistema`, PyQt5) no lugar do `kinfocenter` no "Mais Informações…" | O Centro de Informações do KDE não tem a cara nem a organização do Mac. O nosso segue o System Information: árvore Hardware/Rede/Software, tabela de itens com detalhes chave: valor, USB em árvore, barra de caminho, Salvar .txt/.json |
| 2026-12-24 | Sem root: o que só o root lê fica como "requer administrador" + Autenticar… (pkexec) | Nada roda como root na abertura; a senha fica com o polkit; a saída do `dmidecode`/`ufw` só fica na memória |
| 2026-12-24 | Dados pessoais só na tela, com Ocultar Informações Pessoais | Série, MAC, UUID, nomes do computador e do usuário podem ir para um relatório compartilhado; a opção vale para a tela e para o arquivo salvo; o app não escreve log |
| 2026-12-24 | Cada seção só é lida ao abrir, numa thread | Abre na hora no MacBook 2011; Aplicativos (dpkg) e Fontes (fc-list) são as mais caras (~1 s) e não seguram a janela |

## 7. scripts/publicar/apps.py

```python
    dict(repo='pomar-system-information', nome='Informações do Sistema', en='System Information',
         pagina='informacoes-do-sistema', papel='Informações do Sistema', papel_en='System Information',
         fontes=['infosistema'], bin='macbook-infosistema',
         imagens=['informacoes-do-sistema', 'informacoes-do-sistema-aplicativos'],
         resumo='O relatório do computador: hardware, rede e software numa árvore, com detalhes de cada item e relatório em texto ou JSON.',
         resumo_en='The computer report: hardware, network and software in a tree, with per-item details and a text or JSON report.',
         itens=['Hardware: processador, memória, armazenamento, gráficos e monitores, áudio, câmera, Bluetooth, energia e bateria, PCI, SATA, USB em árvore, Thunderbolt e impressoras',
                'Rede: interfaces, Wi-Fi com a rede atual e as vizinhas, locais (conexões), firewall e volumes de rede',
                'Software: sistema, aplicativos com versão e origem, extensões (módulos do kernel), fontes, itens de início, logs e instalações do apt',
                'Sem senha para abrir; o que exige administrador tem o botão Autenticar… (pkexec), e nada é gravado',
                'Ocultar Informações Pessoais: número de série, MAC e nomes saem da tela e do relatório',
                'Salvar o relatório completo em .txt ou .json (⌘S), busca em todas as seções (⌘F), Atualizar (⌘R)',
                'Leve: cada seção só é lida quando aberta'],
         itens_en=['Hardware: processor, memory, storage, graphics and displays, audio, camera, Bluetooth, power and battery, PCI, SATA, a USB device tree, Thunderbolt and printers',
                   'Network: interfaces, Wi-Fi with the current and nearby networks, locations (connections), firewall and network volumes',
                   'Software: system, applications with version and source, extensions (kernel modules), fonts, startup items, logs and apt installations',
                   'No password to open; what needs an administrator has an Authenticate… button (pkexec), and nothing is stored',
                   'Hide Personal Information: serial numbers, MAC addresses and names leave the screen and the report',
                   'Save the full report as .txt or .json (⌘S), search every section (⌘F), Refresh (⌘R)',
                   'Lightweight: each section is read only when opened'],
         atalhos=[('⌘S', 'salvar o relatório', 'save the report'), ('⌘R', 'atualizar', 'refresh'),
                  ('⌘F', 'buscar em todas as seções', 'search every section'),
                  ('⌘C', 'copiar o item ou a seção', 'copy the item or section'),
                  ('⌥⇧⌘C', 'copiar o caminho da seção', 'copy the section path')]),
```

EQUIVALENCIAS (macOS → Pomar):

| pt | en |
|---|---|
| Informações do Sistema → Informações do Sistema (`macbook-infosistema`) | System Information → Informações do Sistema (`macbook-infosistema`) |
| Sobre Este Mac ▸ Mais Informações… / Relatório do Sistema… → abre Informações do Sistema | About This Mac ▸ More Info… / System Report… → opens Informações do Sistema |
| Informações do Sistema ▸ Arquivo ▸ Salvar / Exportar como Texto → Salvar… .txt ou .json (⌘S) | System Information ▸ File ▸ Save / Export as Text → Salvar… .txt or .json (⌘S) |
| Informações do Sistema ▸ Ocultar informações pessoais → Visualizar ▸ Ocultar Informações Pessoais | System Information ▸ Hide personal information → Visualizar ▸ Ocultar Informações Pessoais |

## 8. Capturas

Para as páginas: `docs/imagens/informacoes-do-sistema.png` (Hardware, claro) e
`docs/imagens/informacoes-do-sistema-aplicativos.png` (Aplicativos com detalhes). As da VM estão no relatório do
agente (claro e escuro).
