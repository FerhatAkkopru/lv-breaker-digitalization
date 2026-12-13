# Sent with every answer. Repeated in each location that adds a header of its own, because nginx does
# not inherit add_header into a location that has any.
#
# Content-Security-Policy: scripts only from this server (no inline script, no eval); styles may be inline
# because the Siemens iX web components set them at run time; images also from blob: (photos are fetched
# with the sign-in header and shown through blob: addresses) and data: (iX icons).
add_header Content-Security-Policy "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' blob: data:; font-src 'self' data:; connect-src 'self' data:; object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'" always;
add_header X-Content-Type-Options "nosniff" always;
add_header X-Frame-Options "DENY" always;
add_header Referrer-Policy "no-referrer" always;
add_header Permissions-Policy "camera=(self), microphone=(), geolocation=(), payment=()" always;
add_header Cross-Origin-Opener-Policy "same-origin" always;
