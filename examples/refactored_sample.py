"""
sample_dirty_code.py  →  refactored by Clean Code Bot
======================================================

/*
 * ════════════════════════════════════════════════════════════════════
 * STEP 1 – CODE ANALYSIS
 * ════════════════════════════════════════════════════════════════════
 *
 * Issues found:
 *
 * [SRP] `calc()` handles six different operations in one function.
 *       Each operation should be its own callable/strategy.
 *
 * [OCP] Adding a new operation requires modifying `calc()` directly,
 *       violating the Open/Closed Principle.
 *
 * [SRP] `user` class handles data storage, logging, AND business logic
 *       all in one place.
 *
 * [DIP] `user.save()` directly opens a hard-coded file path instead of
 *       depending on an abstraction (repository/interface).
 *
 * [NAMING] `n`, `e`, `a` are cryptic single-character attribute names.
 *
 * [DOCS] Zero docstrings anywhere. No type annotations.
 *
 * [SMELLS] `process()` has deep nesting (3 levels) and uses
 *          `type(x) == int` instead of `isinstance()`.
 *
 * [SMELLS] `load_users()` uses bare `except:` which swallows all errors.
 *
 * [SMELLS] `find_user()` uses index-based iteration instead of `next()`.
 *
 * [SMELLS] `stats()` reimplements built-in `statistics` module logic.
 *
 * ════════════════════════════════════════════════════════════════════
 * STEP 2 – REFACTORING PLAN
 * ════════════════════════════════════════════════════════════════════
 *
 * 1. Replace `calc()` with an `OperationRegistry` + strategy pattern  → OCP, SRP
 * 2. Rename `user` → `User`; rename cryptic attrs to full names        → Naming
 * 3. Extract `UserRepository` for file persistence                     → DIP, SRP
 * 4. Extract `UserLogger` for action logging                           → SRP
 * 5. Rewrite `process()` with isinstance(), guard clauses, list-comp   → SRP, Readability
 * 6. Fix `load_users()` bare except → specific `OSError`/`json` errors → Robustness
 * 7. Replace `find_user()` loop with `next()`                          → Pythonic
 * 8. Delegate `stats()` to the `statistics` module                     → DRY
 * 9. Add Google-style docstrings and type annotations everywhere        → Documentation
 * ════════════════════════════════════════════════════════════════════
 */
"""

from __future__ import annotations

import json
import math
import statistics
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Optional, Union

Number = Union[int, float]


# ---------------------------------------------------------------------------
# Calculator – OCP-compliant operation registry
# ---------------------------------------------------------------------------

class Operation(ABC):
    """Abstract base class for a binary (or unary) arithmetic operation."""

    @abstractmethod
    def execute(self, a: Number, b: Number) -> Optional[Number]:
        """
        Execute the operation.

        Args:
            a: The first operand.
            b: The second operand (may be ignored for unary operations).

        Returns:
            The numeric result, or None if the operation is undefined
            (e.g., division by zero).
        """


class AddOperation(Operation):
    """Adds two numbers (SRP: one responsibility)."""

    def execute(self, a: Number, b: Number) -> Number:
        """Return a + b."""
        return a + b


class SubtractOperation(Operation):
    """Subtracts b from a."""

    def execute(self, a: Number, b: Number) -> Number:
        """Return a - b."""
        return a - b


class MultiplyOperation(Operation):
    """Multiplies two numbers."""

    def execute(self, a: Number, b: Number) -> Number:
        """Return a * b."""
        return a * b


class DivideOperation(Operation):
    """Divides a by b; returns None on division by zero."""

    def execute(self, a: Number, b: Number) -> Optional[Number]:
        """
        Return a / b.

        Args:
            a: Dividend.
            b: Divisor.

        Returns:
            The quotient, or None if b is zero.
        """
        if b == 0:
            return None
        return a / b


class PowerOperation(Operation):
    """Raises a to the power of b."""

    def execute(self, a: Number, b: Number) -> Number:
        """Return a ** b."""
        return a ** b


class SqrtOperation(Operation):
    """Computes the square root of a (b is ignored)."""

    def execute(self, a: Number, b: Number) -> float:
        """Return √a."""
        return math.sqrt(a)


class Calculator:
    """
    OCP-compliant calculator that delegates to registered Operation objects.

    New operations can be added without modifying this class.

    Example:
        >>> calc = Calculator()
        >>> calc.calculate(10, 2, "div")
        5.0
    """

    _DEFAULT_OPERATIONS: dict[str, Operation] = {
        "add":  AddOperation(),
        "sub":  SubtractOperation(),
        "mul":  MultiplyOperation(),
        "div":  DivideOperation(),
        "pow":  PowerOperation(),
        "sqrt": SqrtOperation(),
    }

    def __init__(
        self,
        operations: Optional[dict[str, Operation]] = None,
    ) -> None:
        """
        Initialise the calculator.

        Args:
            operations: Optional mapping of operation names to Operation
                instances.  Defaults to the six standard operations.
        """
        self._operations: dict[str, Operation] = (
            operations if operations is not None else dict(self._DEFAULT_OPERATIONS)
        )

    def register(self, name: str, operation: Operation) -> None:
        """
        Register a new operation at runtime (OCP extension point).

        Args:
            name: The string key used to invoke the operation.
            operation: An Operation instance.
        """
        self._operations[name] = operation

    def calculate(self, a: Number, b: Number, op: str) -> Optional[Number]:
        """
        Perform a named calculation.

        Args:
            a: First operand.
            b: Second operand.
            op: Operation name (e.g. ``"add"``, ``"div"``).

        Returns:
            The numeric result, or None when the operation is not defined
            (e.g., division by zero) or the operation name is unknown.
        """
        operation = self._operations.get(op)
        if operation is None:
            raise ValueError(f"Unknown operation: '{op}'. Available: {list(self._operations)}")
        return operation.execute(a, b)


# ---------------------------------------------------------------------------
# Processor – guard-clause rewrite, no deep nesting
# ---------------------------------------------------------------------------

def process_items(items: list[Any]) -> list[Any]:
    """
    Normalise a mixed list of values.

    * ``None`` values are dropped.
    * Positive numbers are doubled.
    * Negative numbers are converted to their absolute value.
    * Zero is kept as zero.
    * Non-numeric values are uppercased strings.

    Args:
        items: The input list, which may contain any types.

    Returns:
        A new list of processed values.

    Example:
        >>> process_items([3, -2, 0, None, "hello"])
        [6, 2, 0, 'HELLO']
    """
    result: list[Any] = []
    for item in items:
        if item is None:
            continue  # drop nulls
        if isinstance(item, (int, float)):
            result.append(abs(item) if item < 0 else item * 2 if item > 0 else 0)
        else:
            result.append(str(item).upper())
    return result


# ---------------------------------------------------------------------------
# Domain model
# ---------------------------------------------------------------------------

@dataclass
class User:
    """
    Represents an application user.

    Attributes:
        name: The user's display name.
        email: The user's email address (used as the unique identifier).
        age: The user's age in years.
        is_active: Whether the account is currently active.
        action_log: Ordered list of timestamped action strings.
    """

    name: str
    email: str
    age: int
    is_active: bool = True
    action_log: list[str] = field(default_factory=list)

    def update(
        self,
        name: Optional[str] = None,
        email: Optional[str] = None,
        age: Optional[int] = None,
    ) -> None:
        """
        Partially update user attributes.

        Args:
            name: New display name, or None to leave unchanged.
            email: New email address, or None to leave unchanged.
            age: New age, or None to leave unchanged.
        """
        if name is not None:
            self.name = name
        if email is not None:
            self.email = email
        if age is not None:
            self.age = age

    def log_action(self, action: str) -> None:
        """
        Append a timestamped action entry to ``action_log``.

        Args:
            action: A short description of the action taken.
        """
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        self.action_log.append(f"{timestamp}: {action}")

    def to_dict(self) -> dict[str, Any]:
        """Serialise the user to a plain dictionary.

        Returns:
            A JSON-serialisable dict with keys
            ``name``, ``email``, ``age``, and ``is_active``.
        """
        return {
            "name": self.name,
            "email": self.email,
            "age": self.age,
            "is_active": self.is_active,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "User":
        """
        Reconstruct a User from a serialised dictionary.

        Args:
            data: A dict as produced by :meth:`to_dict`.

        Returns:
            A new User instance.
        """
        return cls(
            name=data["name"],
            email=data["email"],
            age=data["age"],
            is_active=data.get("is_active", True),
        )


# ---------------------------------------------------------------------------
# Repository (DIP: high-level code depends on this abstraction, not files)
# ---------------------------------------------------------------------------

class UserRepository(ABC):
    """Abstract persistence interface for User objects (DIP)."""

    @abstractmethod
    def save(self, user: User) -> None:
        """Persist a user record."""

    @abstractmethod
    def load_all(self) -> list[User]:
        """Return all persisted user records."""


class JsonFileUserRepository(UserRepository):
    """
    Concrete implementation that stores users as newline-delimited JSON.

    Args:
        file_path: Path to the storage file.
    """

    def __init__(self, file_path: Union[str, Path] = "users.json") -> None:
        self._path = Path(file_path)

    def save(self, user: User) -> None:
        """
        Append a user record to the JSON file.

        Args:
            user: The User instance to persist.

        Raises:
            OSError: If the file cannot be opened for writing.
        """
        with self._path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(user.to_dict()) + "\n")

    def load_all(self) -> list[User]:
        """
        Load all user records from the JSON file.

        Returns:
            A list of User objects.  Returns an empty list if the file
            does not exist or is empty.

        Raises:
            json.JSONDecodeError: If a line contains malformed JSON.
        """
        if not self._path.exists():
            return []
        users: list[User] = []
        with self._path.open("r", encoding="utf-8") as fh:
            for line_number, line in enumerate(fh, start=1):
                line = line.strip()
                if not line:
                    continue
                try:
                    users.append(User.from_dict(json.loads(line)))
                except (json.JSONDecodeError, KeyError) as exc:
                    raise ValueError(
                        f"Corrupt user record on line {line_number}: {exc}"
                    ) from exc
        return users


# ---------------------------------------------------------------------------
# Query helpers
# ---------------------------------------------------------------------------

def find_user_by_email(users: list[User], email: str) -> Optional[User]:
    """
    Return the first user whose email matches, or None.

    Args:
        users: The list of users to search.
        email: The email address to look up.

    Returns:
        The matching User, or None if not found.

    Example:
        >>> find_user_by_email(users, "alice@example.com")
        User(name='Alice', ...)
    """
    return next((u for u in users if u.email == email), None)


# ---------------------------------------------------------------------------
# Statistics
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class DescriptiveStats:
    """
    Immutable container for basic descriptive statistics.

    Attributes:
        mean: Arithmetic mean.
        median: Middle value (or average of two middle values).
        minimum: Smallest value in the sample.
        maximum: Largest value in the sample.
        count: Number of observations.
    """
    mean: float
    median: float
    minimum: float
    maximum: float
    count: int


def compute_stats(numbers: list[Number]) -> DescriptiveStats:
    """
    Compute descriptive statistics for a non-empty list of numbers.

    Args:
        numbers: A non-empty list of numeric values.

    Returns:
        A :class:`DescriptiveStats` instance.

    Raises:
        ValueError: If ``numbers`` is empty.

    Example:
        >>> compute_stats([1, 2, 3, 4, 5])
        DescriptiveStats(mean=3.0, median=3.0, minimum=1, maximum=5, count=5)
    """
    if not numbers:
        raise ValueError("Cannot compute statistics for an empty list.")
    return DescriptiveStats(
        mean=statistics.mean(numbers),
        median=statistics.median(numbers),
        minimum=min(numbers),
        maximum=max(numbers),
        count=len(numbers),
    )
