"""Remote control: Primnox Web using this PC.

With it switched on, this PC keeps one connection open to the Primnox Web
server's relay (web/server/src/relay.ts). A browser signed in to the same
Primnox account opens a link through it and sends the requests the desktop
interface would send to 127.0.0.1:4109; the connector (connector.py) makes them here and sends back the
answers. So Primnox Web shows this PC's own chats, Code sessions and models,
and everything runs here: the model calls, the sandbox, the files.

  crypto.py     each link's own keys, and the seal on every frame
  store.py      on or off, and this PC's name
  policy.py     what a browser using this PC may not ask for
  connector.py  the connection to the relay, and the links through it
  routes.py     /remote, for Settings on this PC only
"""
