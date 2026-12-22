"""
The end-to-end test again, but everything is said in one breath: "Hey Turtle, remind me to
drink water in ten minutes." The words after the name must not get lost.
"""

import sys

import test_end_to_end

if __name__ == "__main__":
    sys.exit(test_end_to_end.main([2.0, "Hey Turtle, remind me to drink water in ten minutes.", 8.0],
                                  heard="remind", reminder="water"))
