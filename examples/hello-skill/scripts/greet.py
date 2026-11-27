#!/usr/bin/env python3
import argparse

parser = argparse.ArgumentParser()
parser.add_argument("--name", default="there")
args = parser.parse_args()
print(f"Hello, {args.name}! Great to see you.")
