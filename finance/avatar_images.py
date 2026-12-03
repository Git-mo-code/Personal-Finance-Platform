"""Validate uploaded avatars and prepare a small PNG for local storage."""
from io import BytesIO

from PIL import Image, ImageOps

from .models import ValidationError


MAX_AVATAR_BYTES = 8 * 1024 * 1024
MAX_AVATAR_PIXELS = 24_000_000
AVATAR_SIZE = (256, 256)


def prepare_avatar(upload):
    if upload is None:
        raise ValidationError('Choose a photo to upload.')
    data = upload.read(MAX_AVATAR_BYTES + 1)
    if not data:
        raise ValidationError('Choose a photo to upload.')
    if len(data) > MAX_AVATAR_BYTES:
        raise ValidationError('Choose a photo that is 8 MB or smaller.')

    try:
        with Image.open(BytesIO(data), formats=('JPEG', 'PNG', 'WEBP')) as image:
            if image.width * image.height > MAX_AVATAR_PIXELS:
                raise ValidationError('Choose a photo with 24 megapixels or fewer.')
            if getattr(image, 'n_frames', 1) != 1:
                raise ValidationError('Choose a static photo.')
            square = ImageOps.fit(ImageOps.exif_transpose(image).convert('RGBA'),
                                  AVATAR_SIZE, method=Image.Resampling.LANCZOS)
    except ValidationError:
        raise
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        raise ValidationError('Choose a readable JPG, PNG or WebP image.') from None

    # Create a fresh image so the saved PNG contains pixels without source metadata.
    clean = Image.new('RGBA', AVATAR_SIZE)
    clean.paste(square)
    result = BytesIO()
    clean.save(result, format='PNG')
    return result.getvalue()
