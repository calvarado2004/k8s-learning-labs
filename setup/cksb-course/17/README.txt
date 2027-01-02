ServiceAccount night-operator in namespace cksb-audit read one of the Secrets
in that namespace. Search the live audit logs under /etc/kubernetes/audit/logs/
(they are root-readable) and write only the Secret name to:

  /opt/course/cksb/17/secret.txt
