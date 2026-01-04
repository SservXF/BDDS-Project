-- Paramètres de la recherche :
-- Départ : 'IDFM:monomodalStopPlace:44493'
-- Arrivée : 'IDFM:monomodalStopPlace:470549'
-- Sauts (Hops) : Entre 5 et 22
-- Condition : Chaque liaison doit faire moins de 10 minutes

WITH RECURSIVE TrajetBus AS (
    
    SELECT 
        c.start_stop_id,
        c.end_stop_id AS current_stop_id,
        
        CAST(c.start_stop_id || ' -> ' || c.end_stop_id AS TEXT) AS path_string,
        
        1 AS depth,
        c.duree_minutes AS total_duration
        
    FROM connections c
    WHERE c.start_stop_id = 'IDFM:monomodalStopPlace:44493' 
      AND c.duree_minutes < 10

    UNION ALL

    
    SELECT 
        t.start_stop_id,           -- On garde l'info du tout début
        c.end_stop_id,             -- On avance au prochain arrêt
        t.path_string || ' -> ' || c.end_stop_id, -- On concatène l'historique
        t.depth + 1,               -- On incrémente le compteur
        t.total_duration + c.duree_minutes
        
    FROM TrajetBus t
    JOIN connections c ON t.current_stop_id = c.start_stop_id
    WHERE 
        t.depth < 22               
        AND c.duree_minutes < 10
)

SELECT 
    path_string, 
    depth, 
    total_duration
FROM TrajetBus
WHERE current_stop_id = 'IDFM:monomodalStopPlace:470549'
  AND depth >= 5;