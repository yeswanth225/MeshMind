# Layered pixel office and motion

The supplied empty room is the backdrop. The supplied transparent desk, computer and chair are composed into five separated stations. Render order is desk → computer → person → chair so the chair occludes the lower body. No replacement furniture is drawn.

Motion plan: hover/focus acknowledges the station with a small person lift and a state tooltip; tap/Enter adds a brief pixel hop without moving the hit target. A backend-confirmed assignment displays an orthogonal route through the aisles and a travelling character. This is a visual representation of coordination, not proof that computation completed. The route remains legible under reduced motion while character travel is omitted. All travel and tap animations are bounded.

The room and furniture source files remain intact. Nested SVG view boxes remove transparent padding and the empty corner watermark from the furniture framing. Existing supplied character files and their rendering filters are retained.
