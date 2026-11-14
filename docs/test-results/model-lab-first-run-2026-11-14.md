# Erster tatsächlicher Fachtest-Lauf auf dem LXC

Vom Nutzer am 14.11.2026 übermittelt:

- Neuer Laborworker mit `worker --enable-writes --use-sudo` gestartet.
- Journal-/Publikationsmeldungen: Version 0 im Leerlauf, dann Version 1 und 2 mit jeweils `neu=1`, `abgelehnt=0`, `wiederholt=0`, `Lücken=0`, `bereinigt=1`.
- Eigener Vordergrundworker mit Strg+C beendet; Abschlussausgabe `mode=run`, `iterations=13`.
- Testclient meldet `test=korbiva-model-lab`, `passed=false`, `resume_same_lab=true`, `app_write_ready=false`, `error_code=read-not-confirmed`, `old_service_actions=[]`, `client_deletes=0`.

Die Logs belegen die initiale Veröffentlichung und zwei angewandte Aufträge im Labor, keinen vollständigen 28-Schritt-Erfolg. Der generische Clientfehler benennt noch weder Konto/Ressource noch HTTP-Status. Die genaue bestätigte Schrittzahl und der offene Auftrag sind aus der vorhandenen privaten Client-Laufdatei lesend zu ermitteln; ursprüngliche IDs/Sequenzen/Bytes und DB bleiben erhalten.

Der geordnete Worker-Stopp allein belegt keine Ursache des fehlgeschlagenen Nextcloud-GET. Keine 403-/ACL-/Token-Ursache ohne weiteren Befund behaupten. Keine Neuplanung, Löschung oder Code-Rebind eines bereits gestarteten Labors. Die neue Diagnose ändert keinen im Laborplan gepinnten Fachcode und sendet keine Aufträge.
