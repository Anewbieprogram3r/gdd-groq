# Neon Noodle Rush: Game Design Document

## Overview

Title: Neon Noodle Rush

Genre: Arcade delivery racer

Platform: PC and mobile

Play length: runs of 3 to 5 minutes, endless mode

Team: 6 students, one semester

You play as Kit, a noodle courier on an electric scooter in the rain-soaked megacity of
Lumen Bay. Deliver bowls before they go cold, dodge traffic, and keep your restaurant open.

## Pillars

- Speed and flow: the player should rarely stop moving.
- Short runs: one more try.
- Street food culture: every district has its own dish.

## Game Loop

### Core Loop

1. Pick up an order at the kitchen.
2. Race to the customer before the Heat Meter runs out.
3. Earn tips, which buy scooter upgrades.
4. Repeat until three orders fail.

## Mechanics

### Heat Meter

Every bowl starts at 100 heat and loses 5 heat per second. Delivering above 50 heat gives a
full tip; below 50 gives half.

### Type A and Type B Customers

- Type A customers tip more for speed.
- Type B customers tip more if the bowl arrives without spills (no crashes on the way).

### Boost and Drift

- Holding drift around corners fills the Boost bar.
- Boost doubles speed for 2 seconds.

### Rivals

Rival courier gangs try to steal orders. The player can bump them off the road. There is no
other combat.

## Characters

### Kit

The player character. A fast-talking courier saving up for her own noodle stall.

### Auntie Mei

Owns the kitchen and gives out orders. Her curry noodles are the most valuable order in the game.

### The Chrome Wolves

The main rival gang. Their leader, Volt, appears as a miniboss race at the end of each district.

## Districts

### Market Row

Tutorial. Narrow streets, slow traffic.

### Skyline Loop

Elevated highways with long drifts. Miniboss race against Volt.

### Harbour Docks

Rain makes the road slippery; drifting is stronger but braking is weaker.

## Unlocks

The Golden Scooter requires 2 keys:

- Key #1: win the Skyline Loop miniboss race.
- Key #2: deliver 50 curry noodle orders.

## Art and Audio

- Neon cyberpunk palette, constant rain, reflections on wet roads.
- Music: synthwave. Tempo rises as the Heat Meter drops.
