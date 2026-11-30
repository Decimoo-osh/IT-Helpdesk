import io
import warnings
from pathlib import Path
from uuid import uuid4
from PIL import Image, UnidentifiedImageError
from werkzeug.utils import secure_filename
from flask import current_app

Image.MAX_IMAGE_PIXELS = 12_000_000


def validate_image(upload):
    raw = upload.read(1024 * 1024 + 1)
    if len(raw) > 1024 * 1024:
        raise ValueError('Images must be at most 1 MB.')
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('error', Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(raw)) as image:
                fmt = image.format
                if fmt not in ('JPEG', 'PNG', 'WEBP'):
                    raise ValueError('Only JPG, PNG and WEBP images are supported.')
                image.verify()
            with Image.open(io.BytesIO(raw)) as image:
                image.load()
                clean = io.BytesIO()
                image.save(clean, format=fmt)
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError, Image.DecompressionBombWarning) as exc:
        raise ValueError('This image is damaged or has unsafe dimensions.') from exc
    data = clean.getvalue()
    if len(data) > 1024 * 1024:
        raise ValueError('The validated image exceeds 1 MB. Please resize it.')
    return data, Image.MIME[fmt], secure_filename(upload.filename)[:150] or 'image'


class Storage:
    def __init__(self, app):
        self.local = app.config['LOCAL_DEV_MODE']
        if self.local:
            self.root = Path(app.config['DATA_DIR']) / 'uploads'
            self.root.mkdir(parents=True, exist_ok=True)
        else:
            from google.cloud import storage
            self.bucket = storage.Client(project=app.config['GCP_PROJECT_ID']).bucket(app.config['GCS_BUCKET_NAME'])

    def upload(self, data, content_type):
        name = uuid4().hex
        if self.local:
            (self.root / name).write_bytes(data)
        else:
            self.bucket.blob(name).upload_from_string(data, content_type=content_type, if_generation_match=0)
        return name

    def read(self, name):
        if len(name) != 32 or any(c not in '0123456789abcdef' for c in name):
            raise ValueError('Invalid storage object.')
        return (self.root / name).read_bytes() if self.local else self.bucket.blob(name).download_as_bytes()

    def delete(self, name):
        if self.local:
            (self.root / name).unlink(missing_ok=True)
        else:
            self.bucket.blob(name).delete()


def storage():
    return current_app.extensions['storage']
