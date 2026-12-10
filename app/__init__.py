"""Night Watch: strict, exact whole-Taka banking simulation."""
import sys

# The contest defines whole integers without a decimal-digit bound.
# PostgreSQL JSONB retains exact numbers; never route them through float.
sys.set_int_max_str_digits(0)
