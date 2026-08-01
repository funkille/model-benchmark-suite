from ranges import parse_ranges
assert parse_ranges('1-3, 7, 10-8') == [1,2,3,7,10,9,8]
