"""config.py — pengaturan dari .env dan pembuat klien MQTT (broker publik HiveMQ, TLS port 8883)."""
import os, re


def clean(s):
    return re.sub(r'[^A-Za-z0-9_-]', '_', str(s or '').strip())


def base(project_id):
    return 'airdrum/' + clean(project_id)


def load_env(path='.env'):
    env = dict(os.environ)
    if os.path.exists(path):
        for line in open(path, encoding='utf-8'):
            line = line.strip()
            if line and not line.startswith('#') and '=' in line:
                k, v = line.split('=', 1)
                env.setdefault(k.strip(), v.strip())
    return env


def settings():
    e = load_env()
    return dict(project_id=clean(e.get('PROJECT_ID', 'airdrum_iot')), host=e.get('MQTT_HOST', 'broker.hivemq.com'),
                port=int(e.get('MQTT_PORT', 8883)), tls=e.get('MQTT_TLS', 'true').lower() == 'true',
                hit_acc=float(e.get('HIT_ACC', 12)))


def make_client(client_id, s):
    import paho.mqtt.client as mqtt
    c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=client_id)
    if s['tls']:
        c.tls_set()
    return c
