FROM busybox:1.36
COPY index.html /srv/index.html
WORKDIR /srv
CMD ["busybox", "httpd", "-f", "-p", "8080", "-h", "/srv"]
