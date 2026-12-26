import type { SignupProfile } from './api'

const cities = ['Bengaluru', 'Chennai', 'Delhi', 'Hyderabad', 'Mumbai', 'Pune']
const allergens = ['peanut', 'tree_nut', 'gluten', 'dairy', 'soy', 'egg', 'shellfish']

export default function SignupFields({ profile }: { profile?: SignupProfile }) {
  return (
    <>
      <div className="form-pair">
        <div>
          <label htmlFor="city">Delivery city</label>
          <select id="city" name="city" required defaultValue={profile?.city ?? ''}>
            <option value="" disabled>Select city</option>
            {cities.map(city => <option key={city} value={city}>{city}</option>)}
          </select>
        </div>
        <div>
          <label htmlFor="diet">Diet</label>
          <select id="diet" name="diet" required defaultValue={profile?.diet ?? ''}>
            <option value="" disabled>Select diet</option>
            <option value="veg">Vegetarian</option>
            <option value="jain">Jain</option>
            <option value="eggetarian">Vegetarian with eggs</option>
            <option value="nonveg">Non-vegetarian / no restriction</option>
          </select>
        </div>
      </div>

      <label htmlFor="address">Delivery address</label>
      <input id="address" name="address" autoComplete="street-address"
        defaultValue={profile?.address ?? ''} placeholder="Street, locality and PIN code" required maxLength={500} pattern=".*\S.*" />

      <fieldset>
        <legend>Allergies (optional)</legend>
        {allergens.map(item => (
          <label key={item}>
            <input type="checkbox" name="allergens" value={item} defaultChecked={profile?.allergens.includes(item)} />
            {item.replace('_', ' ')}
          </label>
        ))}
      </fieldset>

      <label htmlFor="budget">Default budget (₹)</label>
      <input id="budget" name="budget" type="number" min={0}
        max={2147483647} step={1} defaultValue={profile?.budget ?? 500} required />
    </>
  )
}
