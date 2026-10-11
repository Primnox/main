"""Sign-in with GitHub and the encrypted backup to the user's own repo.

The desktop half of the Primnox Web GitHub plan (docs/architecture/ARCHITECTURE_WEB.md §3.5,
§8). There is no server here: everything runs from the `primnox-data` GitHub
App's public client id, because anything secret shipped in an installer is
something anyone can extract.
"""
