from slugify import slugify
assert slugify('Hello, World!') == 'hello-world'
assert slugify('  déjà vu  ') == 'deja-vu'
