"""Mashhoor jagahein (famous spots) per city, offered as ready-made chaupals.
People can add their own mohalla / gaon too (Room.kind = PLACE, created_by = user)."""

FAMOUS_PLACES = {
    "Delhi": ["Chandni Chowk", "Connaught Place", "India Gate", "Lajpat Nagar", "Sarojini Nagar"],
    "Mumbai": ["Marine Drive", "Dadar", "Bandra", "Juhu Beach", "CST"],
    "Bengaluru": ["MG Road", "Koramangala", "Malleshwaram", "Jayanagar"],
    "Hyderabad": ["Charminar", "Hitech City", "Ameerpet", "Tank Bund"],
    "Chennai": ["Marina Beach", "T Nagar", "Mylapore", "Anna Nagar"],
    "Kolkata": ["College Street", "Park Street", "Howrah", "Gariahat"],
    "Pune": ["FC Road", "Shaniwar Wada", "Koregaon Park", "Kothrud"],
    "Ahmedabad": ["Manek Chowk", "Law Garden", "Sabarmati Riverfront", "CG Road"],
    "Jaipur": ["Hawa Mahal", "Johari Bazaar", "MI Road", "Raja Park"],
    "Lucknow": ["Hazratganj", "Aminabad", "Chowk", "Gomti Nagar", "Kapoorthala"],
    "Patna": ["Gandhi Maidan", "Boring Road", "Ashok Rajpath", "Bailey Road"],
    "Indore": ["Rajwada", "Sarafa Bazaar", "56 Dukan", "Vijay Nagar"],
    "Bhopal": ["New Market", "Upper Lake", "MP Nagar", "Bittan Market"],
    "Chandigarh": ["Sector 17", "Sukhna Lake", "Elante", "Sector 22"],
    "Kochi": ["Marine Drive", "Fort Kochi", "MG Road", "Edappally"],
    "Nagpur": ["Sitabuldi", "Futala Lake", "Dharampeth", "Itwari"],
    "Surat": ["Ring Road", "Dumas", "Chowk Bazaar", "Adajan"],
    "Kanpur": ["Mall Road", "Swaroop Nagar", "Moti Jheel", "Kakadeo"],
    "Varanasi": ["Dashashwamedh Ghat", "Assi Ghat", "Lanka", "Godowlia"],
    "Guwahati": ["Fancy Bazaar", "Paltan Bazaar", "Zoo Road", "Uzan Bazaar"],
    "Bhubaneswar": ["Saheed Nagar", "Master Canteen", "Patia", "Unit 1 Market"],
    "Dehradun": ["Paltan Bazaar", "Rajpur Road", "Clock Tower", "Prem Nagar"],
    "Ranchi": ["Main Road", "Firayalal Chowk", "Lalpur", "Kanke Road"],
    "Raipur": ["Jaistambh Chowk", "Telibandha", "Pandri", "Shankar Nagar"],
}


def famous_for(city):
    for name, places in FAMOUS_PLACES.items():
        if name.lower() == (city or "").lower():
            return places
    return []
