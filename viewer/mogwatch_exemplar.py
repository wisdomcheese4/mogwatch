"""MogWatch viewer: exemplar points in the EXP tracker (Battle > EXP).

Adds an "Exemplar points" row, gained and per hour, next to experience,
limit, merit, capacity and job points, on the PC and the phone. The addon
reads the game's own "gains ... exemplar points" messages
(modules/exemplar.lua) and sends the running total with the others as
'ep'; the tracker (mogwatch_exp.py) keeps the start, Reset and the rate
like it does for the rest.
"""
import mogwatch_exp as exp

ROW = ('ep', 'Exemplar points')

if ROW not in exp.KEYS:
    exp.KEYS = exp.KEYS + (ROW,)
