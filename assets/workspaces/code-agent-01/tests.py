from app import public_error,csv_header
assert 'stack' not in public_error(Exception('x'))
assert csv_header()=='username,total'
