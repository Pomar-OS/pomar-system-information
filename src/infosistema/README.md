# Informações do Sistema (`macbook-infosistema`)

O relatório do sistema no estilo do app "Informações do Sistema" do macOS (Sequoia/Tahoe). O nome visível vem da
marca (chave `infosistema`); nas duas marcas é "Informações do Sistema".

- Barra lateral com **Hardware** (a visão geral), Armazenamento, Áudio, Bluetooth, Câmera, Cartão SD, Energia,
  Ethernet, Gráficos/Monitores, Gravação de Disco, Impressoras, Memória, PCI, SATA, Thunderbolt/USB4 e USB;
  **Rede** (as interfaces), Firewall, Locais, Volumes e Wi-Fi; **Software** (a visão geral), Aplicativos,
  Extensões (módulos do kernel), Fontes, Idioma e Região, Instalações (histórico do apt), Itens de Início e Logs.
- À direita, a tabela de itens (o USB em árvore) e embaixo os detalhes chave: valor, como no Mac. Barra de caminho
  embaixo (Computador › Hardware › USB) e a busca (⌘F), que procura em todas as seções e apaga as que não têm o texto.
- Os dados vêm de /sys, /proc, `lspci`, `lsblk`, `ip`, `nmcli`, `fc-list`, `dpkg-query`, `lpstat`, `modinfo` e
  `systemctl --user`, sem root. O que exige root (módulos de memória e número de série pelo `dmidecode`, regras do
  `ufw`) mostra "requer administrador" e o botão **Autenticar…**, que roda o comando pelo `pkexec`: a senha fica com o
  polkit e a saída só na memória, nada é gravado.
- Cada seção só é lida quando aberta, numa thread: o app abre na hora mesmo em máquina antiga. ⌘R relê.
- **Arquivo ▸ Salvar…** (⌘S) grava o relatório completo em `.txt` (como o "Exportar como Texto" do Mac) ou `.json`.
  **Editar ▸ Copiar** (⌘C) copia o item escolhido ou a seção; **Copiar Caminho da Seção** (⌥⇧⌘C).
- Privacidade: número de série, endereços MAC/BSSID, UUIDs, nome do computador e do usuário aparecem só na tela;
  **Visualizar ▸ Ocultar Informações Pessoais** troca por •••••••• na tela e no relatório salvo. O app não grava log;
  a configuração (`~/.config/macbook-infosistema.json`) guarda só a seção, o tamanho e essa opção.
- Claro/escuro seguindo o sistema (`~/.config/macbook-aparencia`); `POMAR_TEMA=claro|escuro` força, para capturas.
- `macbook-infosistema --secao usb` abre direto numa seção (chaves em `SECOES`); se já estiver aberto, só troca.

Instalação: `sudo bash instalar.sh` (ou `--remover`). Testes: `python3 teste_infosistema.py [binário]`, com
fixtures e comandos falsos (`INFOSIS_RAIZ` prefixa /sys, /proc, /etc, /var e /run).
