FROM nginx:1.28.2-alpine3.23

# Copy custom config files to /etc/nginx/conf.d
COPY sites-enabled/ /etc/nginx/conf.d/

# Optional: remove default config if it exists
RUN rm -f /etc/nginx/conf.d/default.conf
