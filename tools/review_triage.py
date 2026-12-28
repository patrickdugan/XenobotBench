"""Compatibility entry point for the installed literature review queue."""

from xenobotbench.review_guard import citation_flags, main, queue

__all__ = ["citation_flags", "main", "queue"]

if __name__ == "__main__":
    main()
