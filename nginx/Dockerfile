FROM nginx:alpine

# Copy custom config files to /etc/nginx/conf.d
COPY nginx/sites-enabled/ /etc/nginx/conf.d/

# Optional: remove default config if it exists
RUN rm -f /etc/nginx/conf.d/default.conf
