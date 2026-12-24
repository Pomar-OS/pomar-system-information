🇧🇷 Português · [🇺🇸 English](README.en.md)

# Pomar Informações do Sistema

O relatório do computador: hardware, rede e software numa árvore, com detalhes de cada item e relatório em texto ou JSON.

Faz parte do **[Pomar OS](https://github.com/Pomar-OS/pomar-os)**, que dá o jeito do Mac a qualquer computador com Ubuntu 24.04, principalmente aos Macs antigos. O desenvolvimento acontece no `pomar-os`; este repositório é uma cópia sincronizada a cada versão, para quem quer estudar ou reaproveitar só este programa.

![Informações do Sistema](https://raw.githubusercontent.com/Pomar-OS/pomar-os/main/docs/imagens/informacoes-do-sistema.webp)

## O que faz

- Hardware: processador, memória, armazenamento, gráficos e monitores, áudio, câmera, Bluetooth, energia e bateria, PCI, SATA, USB em árvore, Thunderbolt e impressoras
- Rede: interfaces, Wi-Fi com a rede atual e as vizinhas, locais (conexões), firewall e volumes de rede
- Software: sistema, aplicativos com versão e origem, extensões (módulos do kernel), fontes, itens de início, logs e instalações do apt
- Sem senha para abrir; o que exige administrador tem o botão Autenticar… (pkexec), e nada é gravado
- Ocultar Informações Pessoais: número de série, MAC e nomes saem da tela e do relatório
- Salvar o relatório completo em .txt ou .json (⌘S), busca em todas as seções (⌘F), Atualizar (⌘R)
- Leve: cada seção só é lida quando aberta

## Atalhos

| Atalho | O que faz |
|---|---|
| ⌘S | salvar o relatório |
| ⌘R | atualizar |
| ⌘F | buscar em todas as seções |
| ⌘C | copiar o item ou a seção |
| ⌥⇧⌘C | copiar o caminho da seção |

## Usar

O jeito mais simples é instalar o Pomar OS inteiro: veja o [guia de instalação](https://github.com/Pomar-OS/pomar-os/blob/main/docs/INSTALAR.md).

Para estudar ou rodar só este programa num Ubuntu 24.04 com KDE Plasma 5, o código está em `src/` (com `src/comum/`, a biblioteca comum dos apps). As dependências de cada app estão na etapa `75-macos.sh` do pomar-os.

Os nomes que aparecem na tela vêm do pacote de marca (`src/comum/marca.py`).

## Testes

Os arquivos `teste_*.py` rodam sem tela (`QT_QPA_PLATFORM=offscreen`), com dados e serviços falsos.

## Licença e autores

GPL-3.0. Criado por **Alan Grossi** e **Claude** (Anthropic), 2026.

