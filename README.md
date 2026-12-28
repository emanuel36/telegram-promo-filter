# Filtro de promoções do Telegram

Lê os posts novos de todos os canais em que a sua conta está e te avisa, por um bot seu, quando
um post contém uma das suas palavras-chave. O aviso traz a foto do post (quando houver), o canal,
a palavra que bateu, o texto do post e o link para abri-lo. O texto vai inteiro até cerca de 1000
caracteres com foto e 4000 sem; acima disso é cortado com "…". Cupons de desconto aparecem
na primeira linha e em monoespaçado: um toque copia. Vídeos e arquivos não são
enviados; o link leva até eles.

Posts só de cupom ("Cupom" na primeira linha, ou um título "Cupons" ou link "Pegar cupom" mais
abaixo) chegam resumidos e sem foto: uma linha por código, com o desconto e a categoria, e links
curtos para a lista, o resgate e o post. Convites para o grupo do próprio canal ficam de fora,
e posts de cupom do KaBuM não são enviados nem listados.

A mesma oferta postada por mais de um canal chega uma vez só, mesmo com texto diferente. Um cupom
volta a avisar depois de 12h, ou antes se vier com um código novo; um produto, depois de 24h, ou
antes se o preço baixar.

Uma mensagem fixada no topo da conversa mostra a última hora em que o filtro estava no ar e, se
houver, os problemas: sem conexão com os canais, fora da tomada, bateria baixa, muito tempo sem
mensagens ou avisos não entregues. Ela se atualiza sozinha a cada 5 minutos, sem notificar; se a
hora parar, o filtro parou.

Ele nunca posta, reage ou marca mensagens como lidas. Grupos e conversas privadas ficam de fora.

## Organização

| Item | Para que serve |
|------|----------------|
| `keywords.txt` | Sua lista, uma linha por item (criada na primeira execução) |
| `.env` | Credenciais (a partir do `.env.example`) |
| `user.session`, `bot.session` | Logins salvos; trate como senha |
| `install.sh` | Instala como serviço que sobe com o computador |
| `deploy/` | Modelo do serviço systemd |

## Preparação (uma vez)

1. **Bot de avisos:** no Telegram, fale com o @BotFather, use `/newbot` e guarde o token. Abra o
   bot criado e toque em **Iniciar**; sem isso ele não consegue te mandar mensagens.
2. **Acesso da conta:** em my.telegram.org, entre em **API development tools**, crie um app
   qualquer e guarde o `api_id` e o `api_hash`.
3. **Seu id:** fale com o @userinfobot e guarde o número que ele mostra.
4. **Configuração:** copie `.env.example` para `.env` e preencha os quatro valores.
5. **Login da conta:** rode `uv run promo-filter --login` e informe o telefone e o código que o
   Telegram enviar.
6. **Serviço:** rode `bash install.sh`. A partir daí, o filtro sobe com o computador e reinicia
   sozinho se cair.

## Uso

**Comandos no bot** (só respondem a você):

| Comando | Efeito |
|---------|--------|
| `/add air fryer` | Adiciona uma expressão |
| `/add iphone -capinha` | Adiciona com exclusão |
| `/del air fryer` | Remove |
| `/list` | Mostra a lista |
| `/cupons` | Cupons das últimas 24h, separados por loja, do mais recente para o mais antigo |
| `/status` | A linha da mensagem fixada, atualizada na hora |

**Arquivo `keywords.txt`:** pode ser editado à mão; o filtro relê sozinho. Linhas com `#` são
comentários.

**Como a comparação funciona:**
- **Maiúsculas e acentos** não importam.
- **Expressões** como `air fryer` precisam aparecer juntas; `airfryer` não conta.
- **Começo de palavra:** `ssd` pega "SSDs", mas não "nossd".
- **Exclusões:** `iphone -capinha` ignora o post quando "capinha" também aparece.
- **Repetições:** o mesmo post em vários canais gera um aviso só a cada 10 minutos.
- **Recuperação:** se a rede cair ou o aparelho reiniciar, ao voltar o filtro verifica os posts
  que chegaram nesse intervalo, até 24 horas para trás. Posts mais antigos são ignorados.

**Logs:** `journalctl --user -u promo-filter -f`.

**Se o serviço parar sozinho** (sessão expirada, token ou `.env` inválido), ele não reinicia em
loop; o motivo aparece nos logs. Corrija, rode `systemctl --user stop promo-filter`, refaça
`uv run promo-filter --login` se for a sessão e depois `systemctl --user restart promo-filter`.

## Rodar num tablet ou celular Android

Funciona pelo Termux, que é um terminal Linux para Android. Termux, Termux:Boot e Termux:API (este
só para a bateria no `/status`) devem vir da mesma fonte: GitHub ou F-Droid. A versão da Play
Store não serve.

1. **Pare a outra máquina** (`systemctl --user disable --now promo-filter`). A mesma sessão
   nunca roda em dois lugares.
2. **Copie a pasta** (com `.env`, os `.session` e o `keywords.txt`) para a home do Termux.
3. **No Termux:** `bash install-termux.sh`. Ele instala o Python, cria o serviço e o deixa
   pronto para subir com o aparelho.
4. **Abra o Termux:Boot uma vez,** para o Android permitir que ele rode na inicialização.
5. **Bateria:** em Configurações → Aplicativos → Termux → Bateria, deixe **sem restrições**. Em
   Samsung, tire o Termux de "apps em suspensão".

**Comandos no Termux:**

| Ação | Comando |
|------|---------|
| Logs | `tail -f $PREFIX/var/log/sv/promo-filter/current` |
| Reiniciar | `sv restart promo-filter` |
| Parar | `sv down promo-filter` |

## Migrar para uma VPS

A mesma sessão nunca pode rodar em duas máquinas ao mesmo tempo: o Telegram invalida o login e
as duas param. Siga esta ordem:

1. **No computador:** `systemctl --user disable --now promo-filter`.
2. **Copie** a pasta inteira (com `.env` e os arquivos `.session`) para a VPS.
3. **Na VPS:** instale o `uv` e rode `bash install.sh`. Se o `loginctl enable-linger` falhar
   por permissão, rode `sudo loginctl enable-linger $USER`.
