"""CSV validation and review. Uploaded files are never stored as raw files."""
import csv
from dataclasses import asdict
import io
from .models import ValidationError, validate_transaction
from .categorization import suggest_category

MAX_ROWS = 500
MAX_BYTES = 1024 * 1024


def fingerprint(values):
    # Category is deliberately excluded: recategorizing is not a new payment.
    return (values['date'], values['kind'], values['amount_cents'],
            ' '.join(values['description'].casefold().split()))


def preview_csv(data, existing):
    if not data or len(data) > MAX_BYTES:
        raise ValidationError('Choose a nonempty CSV file up to 1 MB.')
    try:
        text = data.decode('utf-8-sig')
    except UnicodeDecodeError:
        raise ValidationError('Save the file as UTF-8 CSV and try again.')
    if '\x00' in text:
        raise ValidationError('The file is not valid CSV text.')
    reader = csv.DictReader(io.StringIO(text, newline=''), strict=True)
    try:
        headers = reader.fieldnames
        required = {'date', 'kind', 'amount', 'description'}
        if (not headers or len(headers) != len(set(headers)) or
                not required.issubset(headers) or set(headers) - required - {'category'}):
            raise ValidationError('Use columns date,kind,amount,description and optional category. Download the example.')
        seen = {fingerprint(asdict(record)) for record in existing}
        result = []
        for number, row in enumerate(reader, 2):
            if len(result) >= MAX_ROWS:
                raise ValidationError('Import up to 500 records at a time.')
            item = dict(line=number, values=None, error='', duplicate=False, reason='')
            try:
                if None in row or any(value is None for value in row.values()):
                    raise ValidationError('The number of fields does not match the header.')
                row = {key: value.strip() for key, value in row.items()}
                if not row.get('category'):
                    row['category'], item['reason'] = suggest_category(row['description'], row['kind'])
                else:
                    item['reason'] = 'Category from CSV'
                values = validate_transaction(row)
                key = fingerprint(values)
                item.update(values=values, duplicate=key in seen)
                seen.add(key)
            except ValidationError as error:
                item['error'] = str(error)
            result.append(item)
    except csv.Error:
        raise ValidationError('CSV formatting is invalid. Check the quotes and columns.')
    if not result:
        raise ValidationError('The CSV contains no records.')
    return result
