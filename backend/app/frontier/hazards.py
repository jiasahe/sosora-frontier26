"""Incident types are configuration. The reporting, verification, uncertainty and
road-access code is identical for all of them.

What a preset changes: wording, the causes a resident can pick, one preparedness
question, and how quickly a road observation is treated as stale. What it does NOT
add: any prediction of fire spread, flooding, shaking damage, wind or evacuation
safety. SOSora has no validated model for those and makes no such claim.

``stale_after_min`` values are exercise assumptions, not published standards.
"""

NOT_PREDICTED = ("SOSora does not predict fire spread, flooding, structural damage or evacuation safety. "
                 "It calculates road-graph access from the reports it has.")


def _cause(id, en, es):
    return {"id": id, "en": en, "es": es}


_DEBRIS = _cause("debris", "Trees or debris", "Árboles o escombros")
_LINES = _cause("lines", "Downed power lines", "Cables eléctricos caídos")
_CREW = _cause("crew", "Crew or barrier", "Cuadrilla o barrera")

HAZARDS = {
    "flood": {
        "label": {"en": "Flood", "es": "Inundación"}, "stale_after_min": 120, "exercise": "full",
        "causes": [_cause("water", "Water over the road", "Agua sobre la vía"),
                   _cause("bridge", "Bridge damaged", "Puente dañado"),
                   _cause("washout", "Road washed out", "Vía arrasada"), _DEBRIS],
        "blocked": ["Water is over the road.", "The bridge deck looks damaged.", "The shoulder has washed out."],
        "passable": ["Drove across, water was below the deck.", "One lane is clear."],
        "unknown": ["Cannot see the bridge from here."],
        "question": {"en": "Water covers the road ahead. What do you do?", "es": "El agua cubre la vía. ¿Qué hace?",
                     "options": [{"en": "Drive through slowly", "es": "Cruzar despacio"},
                                 {"en": "Turn around", "es": "Dar la vuelta"}], "answer": 1,
                     "why": {"en": "You cannot judge depth or whether the road is still there. Turn around.",
                             "es": "No se puede saber la profundidad ni si la vía sigue ahí. Dé la vuelta."}}},
    "hurricane": {
        "label": {"en": "Hurricane", "es": "Huracán"}, "stale_after_min": 120, "exercise": "preset",
        "causes": [_cause("water", "Water over the road", "Agua sobre la vía"), _DEBRIS, _LINES,
                   _cause("bridge", "Bridge damaged", "Puente dañado")],
        "blocked": ["Trees and lines are across the road.", "The bridge deck looks damaged.", "Water is over the road."],
        "passable": ["Drove through, branches were cleared.", "One lane is clear."],
        "unknown": ["Cannot see the bridge from here."],
        "question": {"en": "The wind suddenly stops. What do you do?", "es": "El viento se detiene de pronto. ¿Qué hace?",
                     "options": [{"en": "Go outside to check", "es": "Salir a revisar"},
                                 {"en": "Stay inside until officials say it is over", "es": "Quedarse adentro hasta el aviso oficial"}], "answer": 1,
                     "why": {"en": "It may be the eye. Strong wind can return from the other direction.",
                             "es": "Puede ser el ojo. El viento fuerte puede volver en sentido contrario."}}},
    "wildfire": {
        "label": {"en": "Wildfire", "es": "Incendio forestal"}, "stale_after_min": 60, "exercise": "preset",
        "causes": [_cause("smoke", "Heavy smoke", "Humo denso"), _cause("fire", "Fire near the road", "Fuego cerca de la vía"),
                   _DEBRIS, _CREW],
        "blocked": ["Smoke is too thick to see the road.", "Fire crews have closed the road.", "Burning debris is on the road."],
        "passable": ["Drove through, visibility was good.", "One lane is open past the crew."],
        "unknown": ["Cannot see past the smoke from here."],
        "question": {"en": "You are told to evacuate. When do you leave?", "es": "Le piden evacuar. ¿Cuándo sale?",
                     "options": [{"en": "Right away", "es": "De inmediato"},
                                 {"en": "When I can see flames", "es": "Cuando vea llamas"}], "answer": 0,
                     "why": {"en": "Leave when told. Roads fill and smoke can hide the way out.",
                             "es": "Salga cuando se lo indiquen. Las vías se llenan y el humo oculta la salida."}}},
    "earthquake": {
        "label": {"en": "Earthquake", "es": "Terremoto"}, "stale_after_min": 240, "exercise": "preset",
        "causes": [_cause("bridge", "Bridge damaged", "Puente dañado"), _cause("crack", "Road cracked or raised", "Vía agrietada o levantada"),
                   _DEBRIS, _LINES],
        "blocked": ["The bridge joint has shifted.", "The pavement is cracked and raised.", "Rubble is across the road."],
        "passable": ["Drove across, no visible damage.", "One lane is clear."],
        "unknown": ["Cannot see under the bridge from here."],
        "question": {"en": "The ground starts to shake. What do you do?", "es": "El suelo empieza a temblar. ¿Qué hace?",
                     "options": [{"en": "Run outside", "es": "Correr afuera"},
                                 {"en": "Drop, cover, hold on", "es": "Agáchese, cúbrase, sujétese"}], "answer": 1,
                     "why": {"en": "Most injuries come from falling objects while moving.",
                             "es": "La mayoría de las lesiones son por objetos que caen mientras uno se mueve."}}},
    "winter_storm": {
        "label": {"en": "Winter storm", "es": "Tormenta invernal"}, "stale_after_min": 180, "exercise": "preset",
        "causes": [_cause("ice", "Ice on the road", "Hielo en la vía"), _cause("snow", "Deep snow", "Nieve profunda"), _DEBRIS, _LINES],
        "blocked": ["The bridge is iced over and cars are stuck.", "Snow is too deep to pass.", "A tree is down under the ice."],
        "passable": ["Drove across, it had been salted.", "One lane is plowed."],
        "unknown": ["Cannot see the bridge from here."],
        "question": {"en": "The power is out and it is cold. Where can a generator run?", "es": "No hay luz y hace frío. ¿Dónde puede usar un generador?",
                     "options": [{"en": "In the garage with the door open", "es": "En el garaje con la puerta abierta"},
                                 {"en": "Outside, far from windows", "es": "Afuera, lejos de las ventanas"}], "answer": 1,
                     "why": {"en": "Carbon monoxide builds up indoors, even with a door open.",
                             "es": "El monóxido de carbono se acumula adentro, aun con la puerta abierta."}}},
    "tornado": {
        "label": {"en": "Tornado", "es": "Tornado"}, "stale_after_min": 240, "exercise": "preset",
        "causes": [_DEBRIS, _LINES, _cause("vehicle", "Overturned vehicle", "Vehículo volcado"), _CREW],
        "blocked": ["Trees and lines are across the road.", "Roof debris covers both lanes.", "A truck is on its side."],
        "passable": ["Drove through, debris was on the shoulder.", "One lane is clear."],
        "unknown": ["Cannot see past the debris from here."],
        "question": {"en": "A warning sounds. Where do you go?", "es": "Suena la alerta. ¿Adónde va?",
                     "options": [{"en": "Lowest floor, inside room", "es": "Piso más bajo, cuarto interior"},
                                 {"en": "Near a window to watch", "es": "Junto a una ventana para ver"}], "answer": 0,
                     "why": {"en": "Put as many walls as you can between you and the outside.",
                             "es": "Ponga tantas paredes como pueda entre usted y el exterior."}}},
}


def public() -> list:
    return [{"id": k, "label": v["label"], "exercise": v["exercise"], "stale_after_min": v["stale_after_min"]}
            for k, v in HAZARDS.items()]
