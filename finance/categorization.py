"""Small, explainable rules; this is not an AI model."""
import re

RULES = {
    'Food': ('grocery', 'groceries', 'restaurant', 'coffee', 'cafe', 'lunch', 'dinner'),
    'Housing': ('rent', 'electricity', 'utilities', 'water bill'),
    'Transport': ('bus', 'uber', 'lyft', 'gas', 'parking', 'train'),
    'Education': ('tuition', 'textbook', 'textbooks', 'course'),
    'Entertainment': ('cinema', 'movie', 'netflix', 'concert'),
    'Health': ('pharmacy', 'doctor', 'dentist'),
    'Shopping': ('clothes', 'clothing', 'shoes'),
}


def suggest_category(description, kind):
    rules = {'Salary': ('salary', 'payroll', 'paycheck')} if kind == 'income' else RULES
    matches = [(category, word) for category, words in rules.items() for word in words
               if re.search(r'\b' + re.escape(word) + r'\b', description, re.IGNORECASE)]
    if len({category for category, _ in matches}) == 1:
        category, word = matches[0]
        return category, f'Keyword: {word}'
    return 'Other', 'No clear match; please choose a category.'
