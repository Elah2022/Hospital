@echo off
REM Arranca el servidor en HTTPS (certificado de confianza mkcert).
REM En la PC NO sale aviso. En el movil entra a:  https://192.168.20.20:8443
REM (para quitar el aviso en el movil, instala el rootCA de mkcert en el telefono)
python manage.py runserver_plus 0.0.0.0:8443 --cert-file dev_cert.crt --key-file dev_cert.key
