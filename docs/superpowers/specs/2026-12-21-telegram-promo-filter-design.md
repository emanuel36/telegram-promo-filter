# Filtro de promoções do Telegram — design

## Intenção
Canais de promoção postam demais, então as notificações deles ficam desligadas. O filtro lê cada
mensagem nova assim que ela chega e avisa só quando o texto contém uma palavra-chave de interesse.
O aviso traz um link para a mensagem original.

## Objetivos
- **Tempo real:** cada post novo é verificado assim que chega.
- **Escopo:** todos os canais (broadcast) em que a conta está. Grupos, conversas privadas e bots
  ficam de fora.
- **Aviso:** uma mensagem de um bot pessoal (que notifica normalmente) com o nome do canal, a
  palavra-chave que bateu, um trecho do texto e o link da mensagem.
- **Palavras-chave:** `keywords.txt`, editável à mão ou pelos comandos do bot.

## Não-objetivos
- Interface web, histórico, preço-alvo ou extração de preço.
- Varredura de histórico. Exceção: ao reconectar ou religar, recupera os posts perdidos
  nesse intervalo, limitados a 24 horas (decisão de 2026-12-21, após teste no tablet).

## Anti-objetivos
- Postar, reagir ou marcar como lida em nome da conta do usuário.
- Aceitar comandos de qualquer pessoa além do dono.

## Restrições
- Um bot comum não lê canais em que o usuário é só leitor. A leitura precisa usar a conta do
  usuário via MTProto (Telethon, com `api_id`/`api_hash` de my.telegram.org e login por código uma
  vez).
- Roda no PC/notebook Linux hoje e deve migrar para uma VPS só copiando a pasta e reinstalando.

## Abordagens consideradas
- **Userbot (Telethon) + bot do BotFather (escolhida):** o userbot lê os canais e o bot avisa e
  recebe comandos. Mensagens do bot notificam e funcionam pelo celular.
- **Userbot encaminhando para as Mensagens Salvas:** é mais simples, mas não notifica e não dá
  comandos. Descartada.
- **Serviços prontos de terceiros:** exigem entregar a sessão da conta a terceiros. Descartada.

## Decisões do usuário
- **Onde roda:** PC/notebook agora, com possibilidade de migrar para VPS.
- **Lista:** `keywords.txt` e comandos do bot, os dois sobre o mesmo arquivo.
- **Canais:** todos os canais em que a conta está.

## Correspondência (proposta, aceita sem objeção)
- Maiúsculas/minúsculas e acentos são ignorados.
- Uma linha com várias palavras ("air fryer") é uma expressão única.
- Uma linha `termo -exclusão` não avisa se a exclusão aparecer na mensagem (`iphone -capinha`).
- O texto considerado é o da mensagem ou a legenda da mídia.

## Comandos do bot (só respondem ao chat do dono)
- `/add <termo>`, `/del <termo>`, `/list`.

## Implantação
- Python + Telethon; configuração em `.env` (api_id, api_hash, token do bot, chat id do dono).
- Serviço systemd de usuário com reinício automático; `linger` ativado para rodar sem login
  gráfico.
- Sessão do Telethon e `.env` fora do git, com permissão 600.

## Links
- **Canal público:** `https://t.me/<username>/<id>`.
- **Canal privado:** `https://t.me/c/<id interno>/<id>`.

## Fica a cargo de quem constrói
- Deduplicar o mesmo post repostado em vários canais (por exemplo, o mesmo texto em até 10 min).
- Formato exato do aviso e tamanho do trecho.
- Recarregar `keywords.txt` por mtime ou inotify.
