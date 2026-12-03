export type Place = { id: number; name: string; full_name: string; kind: string; parent_id: number | null };

// The selected ID is always the deepest selected place. Changing a parent
// therefore clears every selection below it, including any equipment choice.
export function locationPath(locations: Place[], value: string): Place[] {
  const path: Place[] = [];
  const seen = new Set<number>();
  let node = locations.find(place => String(place.id) === value);
  while (node && !seen.has(node.id)) {
    seen.add(node.id);
    if (node.kind !== 'campus') path.unshift(node);
    node = locations.find(place => place.id === node?.parent_id);
  }
  return path;
}

export default function LocationPicker({ locations, value, onChange, name, required = false, emptyLabel = 'Choose a building or area', complaint = false }: {
  locations: Place[];
  value: string;
  onChange: (value: string) => void;
  name?: string;
  required?: boolean;
  emptyLabel?: string;
  complaint?: boolean;
}) {
  const path = locationPath(locations, value);
  const roots = locations.filter(place => place.kind !== 'campus' && (
    !place.parent_id || locations.some(parent => parent.id === place.parent_id && parent.kind === 'campus')
  ));
  const levels = path.map((parent, index) => ({
    parent,
    selected: path[index + 1],
    children: locations.filter(place => place.kind !== 'campus' && place.parent_id === parent.id && !path.slice(0, index + 1).some(ancestor => ancestor.id === place.id)),
  })).filter((level, index) => index === 0 || level.children.length > 0);

  return <div className="location-picker">
    {name && <input type="hidden" name={name} value={value}/>}
    <label>Building or area
      <select aria-label="Building or area" value={path[0]?.id ?? ''} onChange={event => onChange(event.target.value)} required={required}>
        <option value="">{emptyLabel}</option>
        {roots.map(place => <option key={place.id} value={place.id}>{place.name}</option>)}
      </select>
    </label>
    {!path.length && <label>Floor, room or spot<select aria-label="Exact location" disabled><option>Choose a building or area first</option></select></label>}
    {levels.map(({ parent, selected, children }, index) => <label key={parent.id}>
      {index === 0 ? 'Floor, room or spot' : `Location within ${parent.name}`}
      <select aria-label={index === 0 ? 'Exact location' : `Location within ${parent.name}`} value={selected?.id ?? ''} onChange={event => onChange(event.target.value || String(parent.id))} disabled={!children.length}>
        <option value="">{!children.length ? 'No specific locations listed' : complaint ? 'Other / not listed — add details below' : 'Whole selected area'}</option>
        {children.map(place => <option key={place.id} value={place.id}>{place.name}</option>)}
      </select>
    </label>)}
    {complaint && path.length > 0 && !levels.some(level => level.children.length) && <small className="field-hint">Type the room, floor, staircase or landmark below.</small>}
  </div>;
}
