const families = [
  'Crab Masala', 'Fish Fry', 'Prawn Curry', 'Veg Thali', 'Grilled Chicken Bowl',
  'Millet Khichdi', 'Sprouts Chaat', 'Paneer Tikka Salad', 'Hyderabadi Chicken Biryani', 'Quinoa Salad',
  'Veg Dum Biryani', 'Gulab Jamun', 'Egg Biryani', 'Paneer Biryani', 'Mutton Biryani',
  'Rasmalai', 'Mysore Masala Dosa', 'Rava Upma', 'Masala Dosa', 'Veg Manchurian',
  'Pav Bhaji', 'Bhel Puri', 'Medu Vada', 'Lemon Rice', 'Chilli Paneer',
  'Veg Hakka Noodles', 'Fruit Custard', 'Chocolate Brownie', 'Chettinad Chicken', 'Idli Sambar',
  'Schezwan Fried Rice', 'Vada Pav', 'Dabeli', 'Chicken Kathi Roll', 'Kung Pao Chicken',
  'Egg Fried Rice', 'Pani Puri', 'Peanut Chikki', 'Jeera Rice', 'Dal Makhani',
  'Paneer Butter Masala', 'Kadai Paneer', 'Chole Bhature', 'Aloo Paratha', 'Butter Chicken',
]

export default function DishPhoto({ name }: { name: string }) {
  const family = name.split(' (')[0]
  const index = families.indexOf(family)
  const style = index < 0 ? {
    backgroundImage: family === 'Rogan Josh' ? 'url(/menu3.webp)' : 'url(/paneer.webp)',
    backgroundSize: 'cover',
  } : {
    backgroundImage: `url(/menu${Math.floor(index / 15)}.webp)`,
    backgroundSize: '500% 300%',
    backgroundPosition: `${index % 5 * 25}% ${Math.floor(index % 15 / 5) * 50}%`,
  }
  return <span className="dish-photo" style={style} aria-hidden="true" />
}
