# Filtro de promoções do Telegram — plano de implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development
> (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use
> checkbox (`- [ ]`) syntax for tracking.

**Goal:** Um serviço que lê os posts novos de todos os canais da conta e avisa por um bot quando
algum contém uma palavra-chave, com link para o post.

**Architecture:** Um processo Python com dois clientes Telethon: a conta do usuário (lê os canais)
e um bot do BotFather (envia avisos e recebe `/add`, `/del` e `/list`). A lógica pura (comparação,
lista, links, deduplicação, formato e comandos) fica em módulos sem rede, testados com pytest.
`app.py` só liga tudo.

**Tech Stack:** Python 3.12, Telethon, python-dotenv, pytest, uv, systemd (serviço de usuário).

**Spec:** `docs/superpowers/specs/2026-12-21-telegram-promo-filter-design.md`

## Global Constraints
- Linhas de até 100 caracteres; só imports absolutos (`from promo_filter.x import y`).
- Docstrings no estilo Google nas APIs públicas não triviais.
- Nunca postar, reagir ou marcar como lida com a conta do usuário.
- O bot só responde ao `OWNER_ID`; mensagens de outros são ignoradas em silêncio.
- `.env`, `*.session` e `keywords.txt` ficam no `.gitignore`; `.env` e a sessão com chmod 600.
- Escopo: só canais broadcast (`event.is_channel and not event.is_group`), só mensagens novas
  (sem edições, sem histórico).
- Conventional Commits, assunto ≤50 caracteres, terminando com
  `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. Nunca dar push.

## Review Focus
1. **Mídia sem legenda (texto vazio):** não avisa e não quebra. Teste na Task 1.
2. **Linha só com exclusão (`-capinha`) ou com espaços/comentário:** é ignorada e não casa com
   tudo. Teste na Task 1.
3. **`keywords.txt` ausente na primeira execução:** é criado vazio e `/list` responde "lista
   vazia". Teste na Task 2.
4. **Arquivo editado à mão enquanto o serviço roda:** a próxima mensagem já usa a lista nova
   (recarga por mtime). Teste na Task 2.
5. **O mesmo post em vários canais:** um aviso só dentro de 10 min, e de novo depois disso.
   Teste na Task 3.

---

### Task 1: Comparação de texto

**Files:**
- Create: `pyproject.toml`, `.gitignore`, `promo_filter/__init__.py`, `promo_filter/matching.py`
- Test: `tests/test_matching.py`

**Interfaces:**
- Produces:
  - `normalize(text: str) -> str`: NFKD sem acentos, casefold, tudo que não é letra ou dígito
    vira espaço, espaços colapsados, sem bordas.
  - `@dataclass(frozen=True) class Rule: raw: str; term: str; excludes: tuple[str, ...]`, em que
    `term` e `excludes` já vêm normalizados.
  - `parse_rule(line: str) -> Rule | None`: `None` para linha vazia, linha com `#` ou linha sem
    termo positivo. Tokens com `-` na frente são exclusões; o resto, juntado, é o termo.
  - `parse_rules(lines: Iterable[str]) -> list[Rule]`.
  - `find_match(rules: list[Rule], text: str) -> Rule | None`: devolve a primeira regra que casa.
- Matching (decisão): casa quando o termo aparece no texto normalizado **começando numa fronteira
  de palavra** (`re.search(r"(?<!\w)" + re.escape(term), norm)`). Assim "ssd" casa com "ssds" e
  não com "nossd". A exclusão usa a mesma regra.

- [ ] **Step 1: Init do projeto.** `git init`; `uv init --package --name promo-filter`, ajustado
  para o pacote `promo_filter`; `uv add telethon python-dotenv`; `uv add --dev pytest`.
  `.gitignore`: `.env`, `*.session*`, `keywords.txt`, `.venv/`, `__pycache__/`.
- [ ] **Step 2: Testes que falham** em `tests/test_matching.py`:
  - `normalize("  AÍR-Fryer!! ") == "air fryer"`
  - `find_match(parse_rules(["air fryer"]), "Promo AIR FRYER Mondial")` não é `None`
  - `find_match(parse_rules(["air fryer"]), "airfryer barata")` é `None`
  - `find_match(parse_rules(["ssd"]), "SSDs Kingston")` casa; `"nossd"` não casa
  - `find_match(parse_rules(["iphone -capinha"]), "Capinha iPhone 15")` é `None`;
    `"iPhone 15 128GB"` casa
  - `parse_rule("-capinha") is None`, `parse_rule("   ") is None`,
    `parse_rule("# comentário") is None`
  - `find_match(parse_rules(["ssd"]), "") is None`
- [ ] **Step 3:** `uv run pytest tests/test_matching.py -v` → FAIL (import).
- [ ] **Step 4:** implementar `promo_filter/matching.py`.
- [ ] **Step 5:** `uv run pytest tests/test_matching.py -v` → PASS.
- [ ] **Step 6:** commit `feat: add keyword matching`.

### Task 2: Lista de palavras-chave e comandos do bot

**Files:**
- Create: `promo_filter/keywords.py`, `promo_filter/commands.py`
- Test: `tests/test_keywords.py`, `tests/test_commands.py`

**Interfaces:**
- Consumes: `parse_rules`, `parse_rule`, `normalize`, `Rule` (Task 1).
- Produces:
  - `class KeywordStore(path: Path)`: cria o arquivo vazio se não existir.
    - `rules() -> list[Rule]`: relê o arquivo quando `st_mtime_ns` muda.
    - `entries() -> list[str]`: as linhas válidas, como foram escritas.
    - `add(line: str) -> bool`: `False` se for inválida ou se já existir (compara
      `normalize(raw)`); senão, acrescenta a linha.
    - `remove(line: str) -> bool`: remove a linha com o mesmo `normalize(raw)`, preservando
      comentários e demais linhas.
  - `handle_command(store: KeywordStore, text: str) -> str | None`: `None` se não for comando
    conhecido. Respostas: `/add x` → `"✅ adicionado: x"` / `"já existe ou é inválido: x"`;
    `/del x` → `"🗑 removido: x"` / `"não encontrado: x"`; `/list` → uma linha por item com
    `• ` na frente, ou `"lista vazia"`; `/add` sem argumento → `"uso: /add <termo> [-exclusão]"`.
    Aceita o sufixo `@NomeDoBot` no comando.

- [ ] **Step 1: Testes que falham** (com `tmp_path`):
  - um arquivo ausente é criado; `entries() == []`
  - `add("Air Fryer")` → True; `add("air fryer")` → False; `add("-x")` → False
  - `remove("AIR FRYER")` → True e mantém uma linha `# nota` que já existia
  - escrever o arquivo por fora e avançar o mtime (`os.utime`) → `rules()` reflete a mudança
  - `handle_command(store, "/list")` com lista vazia → `"lista vazia"`;
    `"/add@MeuBot ssd"` → `"✅ adicionado: ssd"`; `"/del nada"` → `"não encontrado: nada"`;
    `"oi"` → `None`
- [ ] **Step 2:** `uv run pytest tests/test_keywords.py tests/test_commands.py -v` → FAIL.
- [ ] **Step 3:** implementar os dois módulos (escrita atômica: arquivo temporário +
  `os.replace`).
- [ ] **Step 4:** a mesma execução → PASS.
- [ ] **Step 5:** commit `feat: add keyword store and bot commands`.

### Task 3: Link, deduplicação e formato do aviso

**Files:**
- Create: `promo_filter/alerts.py`
- Test: `tests/test_alerts.py`

**Interfaces:**
- Consumes: `Rule` (Task 1).
- Produces:
  - `message_link(username: str | None, channel_id: int, msg_id: int) -> str`: com username,
    `https://t.me/<username>/<msg_id>`; sem username, `https://t.me/c/<id>/<msg_id>`, em que
    `<id>` é `channel_id` sem o prefixo `-100` (aceita o id já "puro" do Telethon,
    `PeerChannel.channel_id`).
  - `class Deduper(window_s: float = 600, clock: Callable[[], float] = time.monotonic)`;
    `is_duplicate(text: str) -> bool`: a chave é `normalize(text)`; registra na primeira vez;
    expira depois de `window_s`.
  - `format_alert(channel: str, rule: Rule, text: str, link: str) -> str`: texto simples, sem
    parse mode:
    `"🔔 {rule.raw} — {channel}\n\n{trecho}\n\n{link}"`; o trecho tem até 300 caracteres e
    termina em `…` quando é cortado.

- [ ] **Step 1: Testes que falham:**
  - `message_link("promos", 123, 45) == "https://t.me/promos/45"`
  - `message_link(None, -1001234567890, 45) == "https://t.me/c/1234567890/45"` e
    `message_link(None, 1234567890, 45)` dá o mesmo resultado
  - Deduper com clock falso: 1ª chamada False; 2ª (texto com outra caixa) True; depois de 601 s,
    False
  - `format_alert` com texto de 500 caracteres → trecho de 301 caracteres terminando em `…`,
    contendo o link e `rule.raw`
- [ ] **Step 2:** `uv run pytest tests/test_alerts.py -v` → FAIL.
- [ ] **Step 3:** implementar.
- [ ] **Step 4:** → PASS.
- [ ] **Step 5:** commit `feat: add alert link, dedup and format`.

### Task 4: Aplicação, configuração e serviço

**Files:**
- Create: `promo_filter/config.py`, `promo_filter/app.py`, `.env.example`,
  `deploy/promo-filter.service`, `install.sh`, `README.md`
- Test: `tests/test_config.py`

**Interfaces:**
- Consumes: tudo das Tasks 1 a 3.
- Produces:
  - `@dataclass(frozen=True) class Config: api_id: int; api_hash: str; bot_token: str;
    owner_id: int; data_dir: Path`; `Config.from_env(env: Mapping[str, str]) -> Config`, que
    levanta `ValueError` com o nome da variável que faltou. Variáveis: `TG_API_ID`,
    `TG_API_HASH`, `TG_BOT_TOKEN`, `TG_OWNER_ID`, `PROMO_DATA_DIR` (padrão: a pasta do
    projeto).
  - `main() -> None` (entry point `promo-filter` no pyproject): carrega o `.env`; abre
    `TelegramClient(data_dir/"user", ...)` e `TelegramClient(data_dir/"bot", ...)`
    `.start(bot_token=...)`; usa `KeywordStore(data_dir/"keywords.txt")`.
  - Handler da conta: `events.NewMessage(func=lambda e: e.is_channel and not e.is_group)`. O
    texto vem de `e.raw_text`; se for vazio, retorna. Chama `find_match`; se casar e não for
    duplicado, `bot.send_message(owner_id, format_alert(...), link_preview=False)`. O canal vem
    de `await e.get_chat()` (`title`, `username`).
  - Handler do bot: `events.NewMessage(from_users=owner_id, pattern=r"^/")` →
    `handle_command`; se a resposta não for `None`, `e.reply(resposta)`.
  - Erros num handler são logados (`logging`) e nunca derrubam o processo.
  - Primeiro login: `uv run promo-filter --login` roda `user.start()` interativo (telefone e
    código) e sai. O serviço roda sem `--login` e falha com mensagem clara se não houver sessão.

- [ ] **Step 1: Testes que falham** em `tests/test_config.py`: env completo → Config com
  `api_id` int; sem `TG_BOT_TOKEN` → `ValueError` com "TG_BOT_TOKEN" na mensagem.
- [ ] **Step 2:** `uv run pytest tests/test_config.py -v` → FAIL.
- [ ] **Step 3:** implementar `config.py` e `app.py`.
- [ ] **Step 4:** `uv run pytest -v` → tudo PASS; `uv run python -c "import promo_filter.app"`
  sem erro.
- [ ] **Step 5:** `deploy/promo-filter.service` (unidade de usuário: `WorkingDirectory=%h/...`
  preenchido pelo install, `ExecStart=<uv> run promo-filter`, `Restart=always`,
  `RestartSec=10`, `WantedBy=default.target`). `install.sh`: gera a unidade com o caminho real,
  copia para `~/.config/systemd/user/`, `systemctl --user daemon-reload`,
  `enable --now promo-filter`, `loginctl enable-linger $USER`, `chmod 600 .env *.session`.
- [ ] **Step 6:** `README.md` para o usuário: o que é, como criar o bot no @BotFather, como
  pegar `api_id`/`api_hash` em my.telegram.org e o próprio id (@userinfobot), `/start` no bot,
  `--login`, `install.sh`, comandos do bot, formato do `keywords.txt`, como migrar para a VPS
  (copiar a pasta e rodar `install.sh`), como ver os logs (`journalctl --user -u promo-filter`).
- [ ] **Step 7:** commit `feat: add app entry point and user service`.
- [ ] **Step 8 (com o usuário):** preencher o `.env`, `--login`, `install.sh`, `/add` de um termo
  e conferir que um post real de canal gera o aviso com link que abre o post.
