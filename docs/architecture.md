# Arquitetura

O projeto tem três camadas, separadas para simplificar testes, portais de
empacotamento e contribuições externas.

```
┌─────────────────────────────────────────────────┐
│ GUI (Qt) — sonicake_manager.gui                 │
│   editor, presets, globais, Jam Session         │
├─────────────────────────────────────────────────┤
│ Audio (opcional) — sonicake_manager.audio       │
│   QtMultimedia / JACK via ctypes, afinador      │
├─────────────────────────────────────────────────┤
│ Device API — sonicake_manager.device            │
├─────────────────────────────────────────────────┤
│ Protocol — sonicake_manager.protocol            │
│   framing, CRC, nibble expansion, ACK/NACK      │
├─────────────────────────────────────────────────┤
│ Transport — sonicake_manager.transport          │
│   ALSA sequencer via ctypes/libasound           │
└─────────────────────────────────────────────────┘
```

## Princípios

- **Sem dependência de ambiente específico:** o app roda em qualquer Linux
  com ALSA disponível (X11, Wayland, sessão remota); não toca em nada de
  um ambiente gráfico específico. Configuração e estado ficam em XDG base
  directories (`$XDG_DATA_HOME`, `$XDG_CONFIG_HOME`).
- **Empacotável:** o app é distribuído em código-fonte, via `pip` e como
  Flatpak local; AppImage/RPM/deb são planos futuros. Toda lógica fica em
  código importável, nunca em scripts soltos.
- **Testável sem hardware:** a camada de protocolo é pura (nenhuma
  dependência de rede/MIDI) e cobre CRC, framing, remontagem de pacotes e
  encode/decode de presets. Testes podem rodar em CI sem pedal conectado.
- **On-wire first:** cada byte enviado/recebido está documentado em
  `docs/protocol.md`; nenhum comportamento depende de "magia" escondida
  em binários fechados.

## Layout do repositório

```
src/sonicake_manager/
  __init__.py          # versão
  protocol/            # tudo que é byte-level: CRC, frames, dumps
  transport/           # ALSA sequencer (ctypes) + FakeTransport
  audio/               # monitor Qt/JACK, afinador e medidores (Jam Session)
  decode.py            # decodificadores de dumps (estado, nomes, globais)
  writes.py            # builders de frames de escrita (tabelas + dinâmico)
  device.py            # API de alto nível (leitura de dumps, writes com ACK)
  preset_file.py       # export/import JSON validado do buffer atual
  backup.py            # backup exportável de todo o banco (backup-only)
  names.py             # encode/decode de nomes de preset
  i18n.py              # traduções EN/PT
  cli.py               # ponto de entrada CLI
  gui/                 # PySide6: editor (Import/Export), presets, IR/clone,
                       # globais e a visão experimental Jam Session
  data/                # tabelas de dados (efeitos, mapeamento de comandos)
tests/                 # testes unitários, GUI offscreen e transporte fake
docs/                  # documentação pública
```

## Compatibilidade alvo

- **Runtime:** Python ≥ 3.11, qualquer glibc/Linux padrão (Fedora atomic,
  Debian, Ubuntu/derivatives, Arch). Sem dependências compiladas: o
  transporte ALSA usa `ctypes` sobre `libasound.so.2`. `PySide6` e `numpy`
  são dependências declaradas em `pyproject.toml`.
- **Áudio/MIDI:** ALSA obrigatório (sequenciador MIDI); funciona sob PipeWire
  e sobre ALSA direto. Jam Session usa PipeWire/PulseAudio ou JACK, com o
  backend Qt como alternativa; detalhes em `docs/session.md`.
- **GUI:** Qt (PySide6) — mesma renderização em X11 e Wayland.
- **Empacotamento:** Flatpak local com `org.kde.Platform//6.11` e
  `io.qt.PySide.BaseApp//6.11`. O manifesto pede `--device=all` (acesso ao
  sequenciador ALSA), `--socket=pulseaudio` (enumeração de entrada/saída)
  e `xdg-run/pipewire-0` (cliente JACK de baixa latência), sem permissão
  ampla de filesystem. AppImage e RPM/deb são futuros; o manifesto ainda não
  foi publicado no Flathub.
